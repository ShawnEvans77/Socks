from ..constants.payroll import (
    DEFAULT_DEPARTMENT,
    DEFAULT_DEPT_NUMBER,
    DEFAULT_EXTENSION,
    DEFAULT_PAY_RATE,
    FIRST_PAY_PERIOD,
    LAST_PAY_PERIOD,
    MAX_DEPARTMENT,
    MAX_DEPT_NUMBER,
    MAX_EMPLID,
    MAX_EXTENSION,
    MAX_NAME,
    MAX_PAY_RATE,
)
from ..constants.schedule import WEEKDAYS, weekday_index
from .times import not_a_time, spoken_time
from contextlib import contextmanager
from dataclasses import dataclass
import datetime as d
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
import sqlite3

from . import places
from .files import write_new


DATE_FORMAT = "%m/%d/%Y"
YEAR_PATTERN = r"(19|20)\d\d"
TIME_PATTERN = r"(1[0-2]|0?[1-9])(?::([0-5]\d))?\s*(AM|PM)"

# The numbers 1 to 26 come round every year, so the start date tells periods apart.
PAYROLL_SCHEDULE_SQL = """
    CREATE TABLE payroll_schedule(
        pay_period TEXT NOT NULL,
        start_date TEXT NOT NULL UNIQUE,
        end_date TEXT NOT NULL,
        due_date TEXT NOT NULL DEFAULT '',
        pay_date TEXT NOT NULL DEFAULT ''
    )
"""
DAYS_OFF_SQL = """
    CREATE TABLE days_off(
        invalid_dates TEXT NOT NULL UNIQUE
    )
"""


class DatabaseError(Exception):
    """Base exception for database service failures."""


class ValidationError(DatabaseError):
    """Raised when user-provided data is invalid."""


class DuplicateError(DatabaseError):
    """Raised when a unique database value already exists."""


class NotFoundError(DatabaseError):
    """Raised when a requested row does not exist."""


@dataclass(frozen=True)
class PayPeriod:
    pay_period: str
    start_date: str
    end_date: str
    due_date: str
    pay_date: str


@dataclass(frozen=True)
class Employee:
    name: str
    emplid: str | None
    schedule: tuple[tuple[tuple[str, str], ...], ...]
    pay_rate: str = DEFAULT_PAY_RATE
    department: str = DEFAULT_DEPARTMENT
    dept_number: str = DEFAULT_DEPT_NUMBER
    extension: str = DEFAULT_EXTENSION
    last: str = ""

    @property
    def first(self) -> str:
        return self.name.removesuffix(self.last).strip()


def default_database_path() -> str:
    return str(places.database())


def starter_database_path() -> str:
    return str(places.starter_database())


def create_from_starter(path: str | Path, starter: str | Path) -> bool:
    """Copy the shipped starter database to ``path`` if there is no database there yet.

    Returns True when a copy was made. An existing database is never touched.
    """

    path, starter = Path(path), Path(starter)
    # An empty file is a first start that was cut off, not a database.
    if (path.exists() and path.stat().st_size) or not starter.is_file():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    write_new(path, starter.read_bytes())
    return True


def read_starter(starter: str | Path, read) -> list:
    """Standard rows from the shipped starter database, such as
    ``read_starter(path, SocksDatabase.list_pay_periods)``. Never changes it."""

    if not Path(starter).is_file():  # never let sqlite create an empty one
        return []
    try:
        return read(SocksDatabase(str(starter)))
    except sqlite3.Error:
        return []


def parse_date(value: str) -> str:
    value = value.strip()
    pattern = r"(0?[1-9]|1[012])/(0?[1-9]|[12][0-9]|3[01])/((19|20)\d\d)"

    if not re.fullmatch(pattern, value):
        raise ValidationError("Date must be in MM/DD/YYYY format.")

    try:
        parsed = d.datetime.strptime(value, DATE_FORMAT)
    except ValueError as exc:
        raise ValidationError("Date is not a real calendar date.") from exc

    return parsed.strftime(DATE_FORMAT)


def parse_existing_date(value: str) -> str:
    value = value.strip()

    for date_format in (DATE_FORMAT, "%Y-%m-%d"):
        try:
            return d.datetime.strptime(value, date_format).strftime(DATE_FORMAT)
        except ValueError:
            pass

    raise ValidationError(f"Existing database date {value!r} is not recognized.")


def parse_year(value: str) -> str:
    value = value.strip()

    if not re.fullmatch(YEAR_PATTERN, value):
        raise ValidationError("Year must be a four-digit year between 1900 and 2099.")

    return value


def split_name(name: str) -> tuple[str, str]:
    """(first, last) for a name saved in one piece: only the final word is the last name."""

    parts = name.split()
    return " ".join(parts[:-1]), "".join(parts[-1:])


def _last_name(name: str, saved: str) -> str:
    """The saved last name, or the final word when none was saved or it isn't this name's."""

    return saved if saved and f" {name}".endswith(f" {saved}") else split_name(name)[1]


def _whole_name(name: str, last: str | None) -> tuple[str, str]:
    """The name to save and which part of it is the last name."""

    name = " ".join(name.split())
    if not name:
        raise ValidationError("Employee name cannot be empty.")
    last = " ".join((last or "").split())
    if last and _last_name(name, last) != last:
        raise ValidationError("The last name has to be the end of the name.")
    return name, _last_name(name, last)


def _check_length(text: str, most: int, label: str, unit: str = "letters") -> None:
    if len(text) > most:
        raise ValidationError(f"{label} can't be longer than {most} {unit}.")


def parse_name(value: str, which: str) -> str:
    """A "first" or "last" name, for someone new or a name being changed. Saved ones are
    never checked, so an older, longer one can stay."""

    name = " ".join(value.split())
    if not name:
        raise ValidationError(f"Type a {which} name.")
    _check_length(name, MAX_NAME, f"The {which} name")
    return name


def parse_emplid(value: str) -> str:
    value = value.strip()
    if not value or not (value.isascii() and value.isdigit()):
        raise ValidationError("EMPLID is required and must contain digits only.")
    _check_length(value, MAX_EMPLID, "EMPLID", "digits")
    return value


def parse_department(value: str) -> str:
    """A department's name, such as "Learning Center"."""

    name = " ".join(str(value).split())
    if not name:
        raise ValidationError("Type the department.")
    _check_length(name, MAX_DEPARTMENT, "The department")
    return name


def _parse_digits_and_dashes(value: str, label: str, example: str, most: int) -> str:
    raw = str(value).strip()
    if not re.fullmatch(r"[0-9]+(-[0-9]+)*", raw):
        raise ValidationError(f"{label} must be a number, such as {example}.")
    _check_length(raw, most, label, "digits")
    return raw


def parse_dept_number(value: str) -> str:
    return _parse_digits_and_dashes(value, "Dept number", DEFAULT_DEPT_NUMBER, MAX_DEPT_NUMBER)


def parse_extension(value: str) -> str:
    return _parse_digits_and_dashes(value, "Extension", DEFAULT_EXTENSION, MAX_EXTENSION)


def parse_pay_rate(value: str | int | float | Decimal) -> str:
    """Normalize an hourly pay rate such as "$19.12" or "20" to "19.12" / "20.00"."""

    typed = str(value).strip().removeprefix("$").strip()
    raw = typed.replace(",", "")
    if not re.fullmatch(r"\d+(\.\d{1,2})?|\.\d{1,2}", raw):
        raise ValidationError(
            "Pay rate must be a dollar amount with at most two decimals, such as 19.12."
        )
    # "1,000" is fine, but "9,50" must never become 950.
    if "," in typed and not re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", typed):
        raise ValidationError("Pay rate needs a period before the cents, such as 19.12.")
    try:
        rate = Decimal(raw)
    except InvalidOperation as exc:
        raise ValidationError("Pay rate must be a dollar amount, such as 19.12.") from exc
    if rate <= 0:
        raise ValidationError("Pay rate must be more than $0.00.")
    if rate > MAX_PAY_RATE:
        raise ValidationError(f"Pay rate can't be more than ${MAX_PAY_RATE} an hour.")
    return f"{rate:.2f}"


def format_pay_rate(rate: str) -> str:
    """Return a stored pay rate the way the timesheet shows it, e.g. "$19.12"."""

    return f"${parse_pay_rate(rate)}"


def parse_time(value: str) -> str:
    """Normalize a 12-hour time while preserving minute precision."""
    value = value.strip().upper()
    match = re.fullmatch(TIME_PATTERN, value)
    if not match:
        raise ValidationError(not_a_time(value))

    hour, minute, meridiem = match.groups()
    hour = str(int(hour))
    return f"{hour}:{minute}{meridiem}" if minute else f"{hour}{meridiem}"


def time_minutes(value: str) -> int:
    """Return minutes since midnight for a validated 12-hour time."""
    normalized = parse_time(value)
    match = re.fullmatch(TIME_PATTERN, normalized)
    hour, minute, meridiem = match.groups()
    hour = int(hour) % 12 + (12 if meridiem == "PM" else 0)
    return hour * 60 + int(minute or 0)


def day_hours(segments) -> float:
    """One day's hours: all its minutes, rounded once, like ``toHours`` in time.ts."""

    minutes = sum(time_minutes(end) - time_minutes(start) for start, end in segments)
    return round(minutes / 60, 2)


def add_hours(hours) -> float:
    """Add up hours without the stray digits decimals leave, like ``addHours`` in time.ts."""

    return round(sum(hours, 0.0), 2)


def _labeled_time(value, label: str) -> str:
    """parse_time, naming the field when the time can't be read."""

    try:
        return parse_time(str(value))
    except ValidationError:
        raise ValidationError(not_a_time(value, label)) from None


def normalize_shift_segments(segments) -> tuple[tuple[str, str], ...]:
    """Accept either one legacy start/end pair or an ordered list of shifts."""
    if isinstance(segments, (tuple, list)) and len(segments) == 2 and all(
        isinstance(value, str) for value in segments
    ):
        raw_segments = [] if not any(str(value).strip() for value in segments) else [segments]
    else:
        raw_segments = list(segments)

    if len(raw_segments) > 2:
        raise ValidationError("A day can have at most two shifts.")

    parsed = []
    for number, segment in enumerate(raw_segments):
        if len(segment) != 2:
            raise ValidationError("Each shift needs a start time and an end time.")
        shift = "Second shift " if number else ""
        start, end = (
            _labeled_time(value, f"{shift}{part} time".capitalize())
            for value, part in zip(segment, ("start", "end"))
        )
        start_minutes, end_minutes = time_minutes(start), time_minutes(end)
        end_name = f"{shift}end time".capitalize()
        if end_minutes == start_minutes:
            raise ValidationError(f"{end_name} {spoken_time(end)} is the same as the start time.")
        if end_minutes < start_minutes:
            raise ValidationError(
                f"{end_name} {spoken_time(end)} is before the start time {spoken_time(start)}."
            )
        parsed.append((start_minutes, end_minutes, start, end))

    # Split shifts may be entered in either order; keep them earliest first.
    parsed.sort()
    for earlier, later in zip(parsed, parsed[1:]):
        _, earlier_end, _, earlier_end_text = earlier
        later_start, _, later_start_text, _ = later
        if later_start < earlier_end:
            raise ValidationError(
                f"The second shift starts at {spoken_time(later_start_text)}, "
                f"before the first one ends at {spoken_time(earlier_end_text)}."
            )
        if later_start == earlier_end:
            raise ValidationError(
                "The second shift starts right when the first one ends at "
                f"{spoken_time(earlier_end_text)}. Make them one shift."
            )

    return tuple((start, end) for _, _, start, end in parsed)


def normalize_weekday_segments(weekday: int, segments) -> tuple[tuple[str, str], ...]:
    """Validate one weekday's shifts, naming the weekday in any error."""

    try:
        return normalize_shift_segments(segments)
    except ValidationError as exc:
        raise ValidationError(f"{WEEKDAYS[weekday]}: {exc}") from exc


def parse_pay_period(value: str) -> str:
    value = value.strip()

    if not (value.isascii() and value.isdigit()) or not (
        FIRST_PAY_PERIOD <= int(value) <= LAST_PAY_PERIOD
    ):
        raise ValidationError(
            f"Pay periods are numbered {FIRST_PAY_PERIOD} to {LAST_PAY_PERIOD}."
        )

    return str(int(value))


def parse_period_start(value: str) -> str:
    """The first day of a new or changed pay period. Saved ones are never checked."""

    start = parse_date(value)
    if weekday_index(d.datetime.strptime(start, DATE_FORMAT)) != 0:
        raise ValidationError("Start date must be a Sunday.")
    return start


def add_period_end(start_date: str) -> str:
    start = d.datetime.strptime(parse_date(start_date), DATE_FORMAT)
    return (start + d.timedelta(days=13)).strftime(DATE_FORMAT)


def _dates(period: PayPeriod) -> tuple[d.datetime, d.datetime]:
    return tuple(
        d.datetime.strptime(parse_existing_date(value), DATE_FORMAT)
        for value in (period.start_date, period.end_date)
    )


def _same_number(number: str, start: d.datetime, other_number: str, other_start: d.datetime) -> bool:
    """Whether two periods have one number in the same round of 26. The next round is 364 days on."""

    return number == other_number and abs((start - other_start).days) < 300


def period_clash(period: PayPeriod, saved) -> str:
    """Why ``period`` can't be saved beside the ``saved`` ones, or "" when it can."""

    start, end = _dates(period)
    others = [(other, *_dates(other)) for other in saved]
    for other, other_start, _ in others:
        if _same_number(period.pay_period, start, other.pay_period, other_start):
            return (
                f"Pay period {period.pay_period} already exists, "
                f"{other.start_date} to {other.end_date}."
            )
    for other, other_start, other_end in others:
        if start <= other_end and other_start <= end:
            return (
                f"Start date {period.start_date} overlaps pay period {other.pay_period}, "
                f"{other.start_date} to {other.end_date}."
            )
    return ""


class SocksDatabase:
    """Database service for payroll periods, invalid dates, employees, and shifts."""

    def __init__(self, path: str | None = None):
        if not path:
            path = default_database_path()
            create_from_starter(path, starter_database_path())
        self.path = path

    def connect(self):
        con = sqlite3.connect(self.path)
        con.execute("PRAGMA foreign_keys = ON")
        return con

    @contextmanager
    def connection(self):
        con = self.connect()
        try:
            yield con
            con.commit()
        finally:
            con.close()

    def ensure_schema(self) -> None:
        with self.connection() as con:
            cur = con.cursor()
            # All of it happens, or none: sqlite3 would save each table change on its own.
            cur.execute("BEGIN IMMEDIATE")
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS payroll_schedule(
                    pay_period TEXT,
                    start_date TEXT,
                    end_date TEXT,
                    due_date TEXT,
                    pay_date TEXT
                )
                """
            )
            cur.execute("CREATE TABLE IF NOT EXISTS days_off(invalid_dates TEXT)")
            cur.execute("CREATE TABLE IF NOT EXISTS settings(name TEXT PRIMARY KEY, value TEXT NOT NULL)")
            cur.execute(
                f"""
                CREATE TABLE IF NOT EXISTS employees(
                    employee_id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    emplid TEXT UNIQUE,
                    pay_rate TEXT NOT NULL DEFAULT '{DEFAULT_PAY_RATE}',
                    department TEXT NOT NULL DEFAULT '{DEFAULT_DEPARTMENT}',
                    dept_number TEXT NOT NULL DEFAULT '{DEFAULT_DEPT_NUMBER}',
                    extension TEXT NOT NULL DEFAULT '{DEFAULT_EXTENSION}',
                    last_name TEXT NOT NULL DEFAULT ''
                )
                """
            )
            employee_columns = {
                row[1] for row in cur.execute("PRAGMA table_info(employees)").fetchall()
            }
            # Existing employees keep what used to be the same for everyone.
            for column, default in (
                ("pay_rate", DEFAULT_PAY_RATE), ("department", DEFAULT_DEPARTMENT),
                ("dept_number", DEFAULT_DEPT_NUMBER), ("extension", DEFAULT_EXTENSION),
            ):
                if column not in employee_columns:
                    cur.execute(
                        f"ALTER TABLE employees ADD COLUMN {column} TEXT NOT NULL DEFAULT '{default}'"
                    )
            if "last_name" not in employee_columns:
                # Version 1.8 and earlier saved the name in one piece. See _last_name.
                cur.execute("ALTER TABLE employees ADD COLUMN last_name TEXT NOT NULL DEFAULT ''")
            if "budget" in employee_columns:
                # Version 1.1 and earlier saved only the part after "885-".
                cur.execute("UPDATE employees SET dept_number = '885-' || budget")
                cur.execute("ALTER TABLE employees DROP COLUMN budget")
            legacy_schedule_exists = cur.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='employee_schedule'"
            ).fetchone()
            segments_existed = cur.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='employee_schedule_segments'"
            ).fetchone()
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS employee_schedule_segments(
                    employee_id INTEGER NOT NULL REFERENCES employees(employee_id) ON DELETE CASCADE,
                    weekday INTEGER NOT NULL CHECK(weekday BETWEEN 0 AND 6),
                    segment_index INTEGER NOT NULL CHECK(segment_index BETWEEN 0 AND 1),
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    PRIMARY KEY(employee_id, weekday, segment_index)
                )
                """
            )

            if legacy_schedule_exists and not segments_existed:
                legacy_rows = cur.execute(
                    "SELECT employee_id, weekday, start_time, end_time FROM employee_schedule"
                ).fetchall()
                cur.executemany(
                    """INSERT INTO employee_schedule_segments
                       (employee_id, weekday, segment_index, start_time, end_time)
                       VALUES(?,?,0,?,?)""",
                    [row for row in legacy_rows if row[2] and row[3]],
                )
                cur.execute("DROP TABLE employee_schedule")

            columns = {
                row[1] for row in cur.execute("PRAGMA table_info(payroll_schedule)").fetchall()
            }
            due_column = "due_date" if "due_date" in columns else "''"
            pay_column = "pay_date" if "pay_date" in columns else "''"

            pay_rows = cur.execute(
                f"""
                SELECT rowid, pay_period, start_date, end_date,
                       {due_column} AS due_date, {pay_column} AS pay_date
                FROM payroll_schedule
                ORDER BY rowid
                """
            ).fetchall()
            invalid_rows = cur.execute(
                "SELECT rowid, invalid_dates FROM days_off ORDER BY rowid"
            ).fetchall()

            unique_pay, seen = [], []
            for _, pay_period, start_date, end_date, due_date, pay_date in pay_rows:
                period, start = parse_pay_period(str(pay_period)), parse_existing_date(str(start_date))
                day = d.datetime.strptime(start, DATE_FORMAT)
                if not any(day == other or _same_number(period, day, number, other) for number, other in seen):
                    seen.append((period, day))
                    unique_pay.append((
                        period,
                        start,
                        parse_existing_date(str(end_date)),
                        parse_existing_date(str(due_date)) if due_date else "",
                        parse_existing_date(str(pay_date)) if pay_date else "",
                    ))

            unique_invalid = []
            seen_dates = set()
            for _, invalid_date in invalid_rows:
                date = parse_existing_date(str(invalid_date))
                if date not in seen_dates:
                    seen_dates.add(date)
                    unique_invalid.append((date,))

            # Usually nothing needs fixing, and then the file is left alone.
            table_sql = dict(cur.execute("SELECT name, sql FROM sqlite_master WHERE type='table'"))
            if (
                [row[1:] for row in pay_rows] == unique_pay
                and [row[1:] for row in invalid_rows] == unique_invalid
                and all(
                    table_sql[name].split() == sql.split()
                    for name, sql in (
                        ("payroll_schedule", PAYROLL_SCHEDULE_SQL), ("days_off", DAYS_OFF_SQL),
                    )
                )
            ):
                return

            cur.execute("DROP TABLE payroll_schedule")
            cur.execute("DROP TABLE days_off")
            cur.execute(PAYROLL_SCHEDULE_SQL)
            cur.execute(DAYS_OFF_SQL)
            cur.executemany(
                """
                INSERT INTO payroll_schedule(pay_period,start_date,end_date,due_date,pay_date)
                VALUES(?,?,?,?,?)
                """,
                unique_pay,
            )
            cur.executemany("INSERT INTO days_off(invalid_dates) VALUES(?)", unique_invalid)

    def prints_period_dates(self) -> bool:
        """Whether the PDF says "22: 12/13/26 - 12/26/26" (the default) or only "22"."""
        with self.connection() as con:
            row = con.execute("SELECT value FROM settings WHERE name = 'period_dates'").fetchone()
        return row is None or row[0] == "1"

    def set_prints_period_dates(self, dates: bool) -> None:
        with self.connection() as con:
            con.execute(
                "INSERT OR REPLACE INTO settings(name, value) VALUES('period_dates', ?)",
                ("1" if dates else "0",),
            )

    def list_pay_periods(self) -> list[PayPeriod]:
        with self.connection() as con:
            return self._pay_periods(con)

    @staticmethod
    def _pay_periods(con) -> list[PayPeriod]:
        rows = con.execute(
            """
            SELECT pay_period, start_date, end_date, due_date, pay_date
            FROM payroll_schedule
            ORDER BY CAST(pay_period AS INTEGER), substr(start_date, 7, 4)
            """
        )
        return [PayPeriod(*row) for row in rows]

    def list_invalid_dates(self) -> list[str]:
        with self.connection() as con:
            rows = con.execute(
                """
                SELECT invalid_dates
                FROM days_off
                ORDER BY substr(invalid_dates, 7, 4), substr(invalid_dates, 1, 2), substr(invalid_dates, 4, 2)
                """
            ).fetchall()

        return [row[0] for row in rows]

    def list_employees(self) -> list[Employee]:
        with self.connection() as con:
            employees = con.execute(
                "SELECT employee_id, name, emplid, pay_rate, department, dept_number, extension, "
                "last_name FROM employees ORDER BY employee_id"
            ).fetchall()
            shifts = con.execute(
                "SELECT employee_id, weekday, start_time, end_time "
                "FROM employee_schedule_segments "
                "ORDER BY employee_id, weekday, segment_index"
            ).fetchall()

        schedules = {row[0]: [[] for _ in range(7)] for row in employees}
        for employee_id, weekday, start_time, end_time in shifts:
            schedules[employee_id][weekday].append((start_time, end_time))

        return [
            Employee(
                name,
                emplid,
                tuple(tuple(day) for day in schedules[employee_id]),
                *details,
                _last_name(name, last),
            )
            for employee_id, name, emplid, *details, last in employees
        ]

    def create_employee(
        self,
        name: str,
        schedule,
        emplid: str | None = None,
        pay_rate: str = DEFAULT_PAY_RATE,
        department: str = DEFAULT_DEPARTMENT,
        dept_number: str = DEFAULT_DEPT_NUMBER,
        extension: str = DEFAULT_EXTENSION,
        last: str | None = None,
    ) -> Employee:
        """Add someone. Without ``last``, the last name is the final word of ``name``."""
        name, last = _whole_name(name, last)
        if len(schedule) != 7:
            raise ValidationError("An employee schedule must contain seven weekdays.")

        normalized_schedule = tuple(
            normalize_weekday_segments(weekday, day) for weekday, day in enumerate(schedule)
        )

        normalized_emplid = parse_emplid(emplid) if emplid is not None else None
        details = (
            parse_pay_rate(pay_rate), parse_department(department),
            parse_dept_number(dept_number), parse_extension(extension), last,
        )
        with self.connection() as con:
            cur = con.cursor()
            try:
                cur.execute(
                    "INSERT INTO employees"
                    "(name, emplid, pay_rate, department, dept_number, extension, last_name) "
                    "VALUES(?,?,?,?,?,?,?)",
                    (name, normalized_emplid, *details),
                )
            except sqlite3.IntegrityError as exc:
                raise DuplicateError("Employee name or EMPLID already exists.") from exc
            self._add_shifts(cur, cur.lastrowid, enumerate(normalized_schedule))

        return Employee(name, normalized_emplid, normalized_schedule, *details)

    def set_employee_schedule(self, name: str, weekday: int, segments) -> tuple[tuple[str, str], ...]:
        """Replace one Sunday-first weekday schedule with up to two intervals, earliest first."""
        if not isinstance(weekday, int) or not 0 <= weekday <= 6:
            raise ValidationError("Weekday must be an integer from 0 (Sunday) to 6 (Saturday).")
        normalized = normalize_weekday_segments(weekday, segments)
        with self.connection() as con:
            cur = con.cursor()
            employee = cur.execute(
                "SELECT employee_id FROM employees WHERE name=? COLLATE NOCASE", (name.strip(),)
            ).fetchone()
            if not employee:
                raise NotFoundError(f"Employee {name!r} does not exist.")
            employee_id = employee[0]
            cur.execute(
                "DELETE FROM employee_schedule_segments WHERE employee_id=? AND weekday=?",
                (employee_id, weekday),
            )
            self._add_shifts(cur, employee_id, [(weekday, normalized)])
        return normalized

    @staticmethod
    def _add_shifts(cur, employee_id: int, days) -> None:
        """Save the shifts of each (weekday, segments) pair in ``days``."""
        cur.executemany(
            """INSERT INTO employee_schedule_segments
               (employee_id, weekday, segment_index, start_time, end_time)
               VALUES(?,?,?,?,?)""",
            [
                (employee_id, weekday, index, start, end)
                for weekday, segments in days
                for index, (start, end) in enumerate(segments)
            ],
        )

    def update_employee(
        self, name: str, new_name: str, schedule, emplid: str | None, pay_rate: str,
        department: str, dept_number: str, extension: str, last: str | None = None,
    ) -> None:
        """Save everything about an employee together, or nothing if any of it is refused."""
        new_name, last = _whole_name(new_name, last)
        if len(schedule) != 7:
            raise ValidationError("An employee schedule must contain seven weekdays.")
        normalized_schedule = [
            normalize_weekday_segments(weekday, day) for weekday, day in enumerate(schedule)
        ]
        emplid = parse_emplid(emplid) if emplid is not None else None
        details = (
            parse_pay_rate(pay_rate), parse_department(department),
            parse_dept_number(dept_number), parse_extension(extension), last,
        )
        with self.connection() as con:
            cur = con.cursor()
            employee = cur.execute(
                "SELECT employee_id FROM employees WHERE name=? COLLATE NOCASE", (name.strip(),)
            ).fetchone()
            if not employee:
                raise NotFoundError(f"Employee {name!r} does not exist.")
            employee_id = employee[0]
            try:
                cur.execute("UPDATE employees SET name=? WHERE employee_id=?", (new_name, employee_id))
            except sqlite3.IntegrityError as exc:
                raise DuplicateError(f"{new_name} already exists.") from exc
            try:
                cur.execute("UPDATE employees SET emplid=? WHERE employee_id=?", (emplid, employee_id))
            except sqlite3.IntegrityError as exc:
                raise DuplicateError(f"EMPLID {emplid} is already assigned to another employee.") from exc
            cur.execute(
                "UPDATE employees SET pay_rate=?, department=?, dept_number=?, extension=?, "
                "last_name=? WHERE employee_id=?",
                (*details, employee_id),
            )
            cur.execute("DELETE FROM employee_schedule_segments WHERE employee_id=?", (employee_id,))
            self._add_shifts(cur, employee_id, enumerate(normalized_schedule))

    def set_employee_emplid(self, name: str, emplid: str) -> str:
        name = name.strip()
        emplid = parse_emplid(emplid)
        with self.connection() as con:
            cur = con.cursor()
            if not cur.execute(
                "SELECT employee_id FROM employees WHERE name=? COLLATE NOCASE", (name,)
            ).fetchone():
                raise NotFoundError(f"Employee {name!r} does not exist.")
            try:
                cur.execute("UPDATE employees SET emplid=? WHERE name=? COLLATE NOCASE", (emplid, name))
            except sqlite3.IntegrityError as exc:
                raise DuplicateError(f"EMPLID {emplid} is already assigned to another employee.") from exc

        return emplid

    def _set_employee_detail(self, name: str, column: str, value: str) -> str:
        with self.connection() as con:
            result = con.execute(
                f"UPDATE employees SET {column}=? WHERE name=? COLLATE NOCASE", (value, name.strip()),
            )
            if result.rowcount == 0:
                raise NotFoundError(f"Employee {name!r} does not exist.")
        return value

    def set_employee_pay_rate(self, name: str, pay_rate: str) -> str:
        return self._set_employee_detail(name, "pay_rate", parse_pay_rate(pay_rate))

    def set_employee_department(self, name: str, department: str) -> str:
        return self._set_employee_detail(name, "department", parse_department(department))

    def set_employee_dept_number(self, name: str, dept_number: str) -> str:
        return self._set_employee_detail(name, "dept_number", parse_dept_number(dept_number))

    def set_employee_extension(self, name: str, extension: str) -> str:
        return self._set_employee_detail(name, "extension", parse_extension(extension))

    def rename_employee(self, name: str, new_name: str, last: str | None = None) -> str:
        new_name, last = _whole_name(new_name, last)
        with self.connection() as con:
            try:
                result = con.execute(
                    "UPDATE employees SET name=?, last_name=? WHERE name=? COLLATE NOCASE",
                    (new_name, last, name.strip()),
                )
            except sqlite3.IntegrityError as exc:
                raise DuplicateError(f"{new_name} already exists.") from exc
            if result.rowcount == 0:
                raise NotFoundError(f"Employee {name!r} does not exist.")
        return new_name

    def delete_employee(self, name: str) -> None:
        name = name.strip()
        with self.connection() as con:
            result = con.execute("DELETE FROM employees WHERE name=? COLLATE NOCASE", (name,))
            if result.rowcount == 0:
                raise NotFoundError(f"Employee {name!r} does not exist.")

    @staticmethod
    def _new_period(number: str, start_date: str, due_date: str, pay_date: str) -> PayPeriod:
        start = parse_period_start(start_date)
        return PayPeriod(
            number, start, add_period_end(start), parse_date(due_date), parse_date(pay_date))

    @staticmethod
    def _add_period(con, period: PayPeriod) -> None:
        con.execute(
            """
            INSERT INTO payroll_schedule(pay_period,start_date,end_date,due_date,pay_date)
            VALUES(?,?,?,?,?)
            """,
            (period.pay_period, period.start_date, period.end_date, period.due_date, period.pay_date),
        )

    def create_pay_period(
        self, pay_period: str, start_date: str, due_date: str, pay_date: str
    ) -> PayPeriod:
        period = self._new_period(parse_pay_period(pay_period), start_date, due_date, pay_date)
        with self.connection() as con:
            if clash := period_clash(period, self._pay_periods(con)):
                raise DuplicateError(clash)
            self._add_period(con, period)
        return period

    def update_pay_period(
        self, saved_start: str, start_date: str, due_date: str, pay_date: str
    ) -> PayPeriod:
        """Change the dates of the pay period that starts on ``saved_start``."""

        saved_start = parse_date(saved_start)
        with self.connection() as con:
            others = {period.start_date: period for period in self._pay_periods(con)}
            saved = others.pop(saved_start, None)
            if saved is None:
                raise NotFoundError("That pay period doesn't exist anymore.")
            period = self._new_period(saved.pay_period, start_date, due_date, pay_date)
            # Other dates can be fixed even on one that already overlapped.
            if period.start_date != saved_start and (clash := period_clash(period, others.values())):
                raise DuplicateError(clash)
            con.execute(
                """
                UPDATE payroll_schedule
                SET start_date=?, end_date=?, due_date=?, pay_date=?
                WHERE start_date=?
                """,
                (period.start_date, period.end_date, period.due_date, period.pay_date, saved_start),
            )
        return period

    def delete_pay_period(self, start_date: str) -> str:
        """Delete the pay period that starts on this date. Returns its number."""

        with self.connection() as con:
            deleted = con.execute(
                "DELETE FROM payroll_schedule WHERE start_date=? RETURNING pay_period",
                (parse_date(start_date),),
            ).fetchone()
        if deleted is None:
            raise NotFoundError("That pay period doesn't exist anymore.")
        return deleted[0]

    @staticmethod
    def _missing(periods, saved: list[PayPeriod]) -> list[PayPeriod]:
        missing = []
        for period in periods:
            if not period_clash(period, saved + missing):
                missing.append(period)
        return missing

    def missing_pay_periods(self, periods) -> list[PayPeriod]:
        """The ones ``restore_pay_periods`` would add."""

        return self._missing(periods, self.list_pay_periods())

    def restore_pay_periods(self, periods) -> list[PayPeriod]:
        """Put back any of ``periods`` that fit beside the saved ones.

        Pay periods that already exist are left exactly as they are, so a
        restore only ever adds rows. Returns the pay periods that were added.
        """

        with self.connection() as con:
            restored = self._missing(periods, self._pay_periods(con))
            for period in restored:
                self._add_period(con, period)
        return restored

    def count_pay_periods_in_year(self, year: str) -> int:
        year = parse_year(year)

        with self.connection() as con:
            return con.execute(
                "SELECT COUNT(*) FROM payroll_schedule WHERE start_date LIKE ? AND end_date LIKE ?",
                (f"__/__/{year}", f"__/__/{year}"),
            ).fetchone()[0]

    def delete_pay_periods_in_year(self, year: str) -> int:
        year = parse_year(year)

        with self.connection() as con:
            result = con.execute(
                "DELETE FROM payroll_schedule WHERE start_date LIKE ? AND end_date LIKE ?",
                (f"__/__/{year}", f"__/__/{year}"),
            )
            return result.rowcount

    def create_invalid_date(self, invalid_date: str) -> str:
        date = parse_date(invalid_date)

        with self.connection() as con:
            try:
                con.execute("INSERT INTO days_off(invalid_dates) VALUES(?)", (date,))
            except sqlite3.IntegrityError as exc:
                raise DuplicateError(f"Invalid date {date} already exists.") from exc

        return date

    def missing_invalid_dates(self, dates) -> list[str]:
        saved = set(self.list_invalid_dates())
        return [date for date in dates if date not in saved]

    def restore_invalid_dates(self, dates) -> list[str]:
        """Put back any of ``dates`` that are missing. Returns the ones added."""

        with self.connection() as con:
            return [
                date for date in map(parse_date, dates)
                if con.execute(
                    """
                    INSERT INTO days_off(invalid_dates)
                    SELECT ? WHERE NOT EXISTS (SELECT 1 FROM days_off WHERE invalid_dates=?)
                    """,
                    (date, date),
                ).rowcount
            ]

    def update_invalid_date(self, old_date: str, new_date: str) -> str:
        old = parse_date(old_date)
        new = parse_date(new_date)

        with self.connection() as con:
            cur = con.cursor()
            if not cur.execute("SELECT 1 FROM days_off WHERE invalid_dates=?", (old,)).fetchone():
                raise NotFoundError(f"Invalid date {old} does not exist.")
            if cur.execute("SELECT 1 FROM days_off WHERE invalid_dates=?", (new,)).fetchone():
                raise DuplicateError(f"Invalid date {new} already exists.")
            cur.execute("UPDATE days_off SET invalid_dates=? WHERE invalid_dates=?", (new, old))

        return new

    def delete_invalid_date(self, invalid_date: str) -> None:
        date = parse_date(invalid_date)

        with self.connection() as con:
            result = con.execute("DELETE FROM days_off WHERE invalid_dates=?", (date,))
            if result.rowcount == 0:
                raise NotFoundError(f"Invalid date {date} does not exist.")

    def count_invalid_dates_in_year(self, year: str) -> int:
        year = parse_year(year)

        with self.connection() as con:
            return con.execute(
                "SELECT COUNT(*) FROM days_off WHERE invalid_dates LIKE ?",
                (f"__/__/{year}",),
            ).fetchone()[0]

    def delete_invalid_dates_in_year(self, year: str) -> int:
        year = parse_year(year)

        with self.connection() as con:
            result = con.execute(
                "DELETE FROM days_off WHERE invalid_dates LIKE ?",
                (f"__/__/{year}",),
            )
            return result.rowcount
