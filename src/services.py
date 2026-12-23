"""Prompt-free timesheet logic shared by the web and terminal apps.

Everything here takes plain values and returns plain values (or raises
``ValidationError``), so no request can leak state into another one.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import calendar_view
from .constants.payroll import DEFAULT_DEPARTMENT, DEFAULT_DEPT_NUMBER, DEFAULT_EXTENSION
from .constants.schedule import DAYS_PER_PAY_PERIOD, DAYS_PER_WEEK, WEEKDAYS, weekday_index
from .objects.schedule_table import ScheduleTable
from .objects.sheet_writer import SheetWriter
from .utils.times import not_a_time, spoken_time
from .utils.database import (
    DATE_FORMAT,
    DatabaseError,
    ValidationError,
    add_hours,
    day_hours,
    normalize_shift_segments,
    parse_date,
    parse_department,
    parse_dept_number,
    parse_emplid,
    parse_extension,
    parse_pay_rate,
    parse_time,
    time_minutes,
)

_INPUT_TIME = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?")
_INPUT_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


# ─── Time and date conversion ────────────────────────────────────────────────

def time_from_input(value: str | None) -> str:
    """Turn a browser time ("14:15") or typed time ("2:15PM") into Socks format."""

    value = (value or "").strip()
    match = _INPUT_TIME.fullmatch(value)
    if not match:
        return parse_time(value)

    hour, minute = int(match.group(1)), match.group(2)
    meridiem = "AM" if hour < 12 else "PM"
    hour = hour % 12 or 12
    return parse_time(f"{hour}{meridiem}" if minute == "00" else f"{hour}:{minute}{meridiem}")


def date_from_input(value: str | None, label: str = "Date") -> str:
    """Turn a browser date ("2026-11-13") or typed MM/DD/YYYY into MM/DD/YYYY."""

    value = (value or "").strip()
    if not value:
        raise ValidationError(f"{label} is required.")
    if _INPUT_DATE.fullmatch(value):
        try:
            value = dt.datetime.strptime(value, "%Y-%m-%d").strftime(DATE_FORMAT)
        except ValueError as exc:
            raise ValidationError(f"{label} is not a real calendar date.") from exc
    try:
        return parse_date(value)
    except ValidationError as exc:
        raise ValidationError(f"{label}: {exc}") from exc


def parse_intervals(start1, end1, start2, end2) -> tuple[tuple[str, str], ...]:
    """Validate up to two start/end pairs. All blank means no work."""

    raw = [(value or "").strip() for value in (start1, end1, start2, end2)]
    first, second = raw[:2], raw[2:]

    if any(first) != all(first) or any(second) != all(second):
        raise ValidationError("Each shift needs both a start time and an end time.")
    if any(second) and not any(first):
        raise ValidationError("Fill in the first shift before adding a second one.")

    names = ("Start time", "End time", "Second shift start time", "Second shift end time")
    read = []
    for name, value in zip(names, raw):
        try:
            read.append(time_from_input(value) if value else "")
        except ValidationError:
            raise ValidationError(not_a_time(value, name)) from None
    segments = [(read[at], read[at + 1]) for at in (0, 2) if read[at]]
    return normalize_shift_segments(segments)


def format_shifts(segments) -> str:
    return ", ".join(f"{spoken_time(start)} to {spoken_time(end)}" for start, end in segments)


def shift_minutes(segments) -> int:
    """Total minutes, leaving out a stored shift that can't be read."""

    total = 0
    for start, end in segments:
        try:
            total += max(0, time_minutes(end) - time_minutes(start))
        except ValidationError:
            continue
    return total


def shift_fields(segments) -> list[str]:
    """The four Start and End values for one day, blank where there is no shift."""

    times = [spoken_time(value) for segment in segments[:2] for value in segment]
    return times + [""] * (4 - len(times))


def join_words(words) -> str:
    """["Mon", "Tue", "Wed"] as "Mon, Tue and Wed"."""

    words = list(words)
    return " and ".join([", ".join(words[:-1]), words[-1]] if len(words) > 1 else words)


def join_days(names) -> str:
    """Join day names. "Tue, Dec 1" loses its comma when it isn't the only one."""

    names = list(names)
    return join_words(name.replace(",", "") for name in names) if len(names) > 1 else join_words(names)


# ─── Names ───────────────────────────────────────────────────────────────────

def normalized_name(name: str) -> str:
    return " ".join((name or "").split()).casefold()


def find_employee(employees, name: str):
    target = normalized_name(name)
    if not target:
        return None
    return next(
        (employee for employee in employees if normalized_name(employee.name) == target),
        None,
    )


def department_defaults(employees) -> dict[str, str]:
    """What a new employee starts with: the department of the person added last,
    since people sharing a copy of Socks usually share one."""

    if employees:
        last = employees[-1]
        return {"department": last.department, "dept_number": last.dept_number, "extension": last.extension}
    return {
        "department": DEFAULT_DEPARTMENT,
        "dept_number": DEFAULT_DEPT_NUMBER,
        "extension": DEFAULT_EXTENSION,
    }


def split_name(name: str) -> tuple[str, str]:
    """Return (first, last); everything before the final word is the first name."""

    parts = name.split()
    if len(parts) < 2:
        return "", "".join(parts)
    return " ".join(parts[:-1]), parts[-1]


# ─── Employees ───────────────────────────────────────────────────────────────

def _clean(data: dict, key: str) -> str:
    value = data.get(key)
    return " ".join(value.split()) if isinstance(value, str) else ""


def is_schedule(rows) -> bool:
    """Seven days of four Start and End texts, as ``shift_fields`` gives them."""

    return isinstance(rows, list) and len(rows) == len(WEEKDAYS) and all(
        isinstance(row, list) and len(row) == 4 and all(isinstance(text, str) for text in row)
        for row in rows
    )


def save_employee(db, data: dict, employee=None) -> tuple[str, dict, dict]:
    """Add someone, or change ``employee``, from what was typed in the form.

    Checks every field at once. Returns the name, what is wrong with each field and
    what is wrong with each weekday. Nothing is saved while anything is wrong.
    """

    everyone = db.list_employees()
    values, errors, day_errors = {}, {}, {}
    schedule = []

    def check(key, parse):
        try:
            values[key] = parse(_clean(data, key))
        except ValidationError as exc:
            errors[key] = str(exc)

    if employee is not None and not employee.emplid and not _clean(data, "emplid"):
        values["emplid"] = None  # saved without one, and can stay that way
    else:
        check("emplid", parse_emplid)
        if any(
            other.emplid == values.get("emplid")
            for other in everyone if other.emplid and (employee is None or other.name != employee.name)
        ):
            errors["emplid"] = f"EMPLID {values['emplid']} is already assigned to another employee."
    check("payRate", parse_pay_rate)
    check("department", parse_department)
    check("deptNumber", parse_dept_number)
    check("extension", parse_extension)
    for weekday, row in enumerate(data["schedule"]):
        try:
            schedule.append(parse_intervals(*row))
        except ValidationError as exc:
            day_errors[weekday] = str(exc)

    name = _read_name(data, everyone, errors, employee)
    if errors or day_errors:
        return name, errors, day_errors

    details = (
        schedule, values["emplid"], values["payRate"],
        values["department"], values["deptNumber"], values["extension"],
    )
    try:
        if employee is None:
            db.create_employee(name, *details)
        else:
            db.update_employee(employee.name, name, *details)
    except DatabaseError as exc:
        about_emplid = employee is not None and str(exc).startswith("EMPLID")
        errors["emplid" if about_emplid else "first"] = str(exc)
    return name, errors, day_errors


def _read_name(data: dict, everyone, errors: dict, employee) -> str:
    first, last = _clean(data, "first"), _clean(data, "last")
    name = " ".join(f"{first} {last}".split())
    if employee is not None and name == employee.name:
        return name  # unchanged, even if it was saved as a single word
    if not first:
        errors["first"] = "Type a first name."
    if not last:
        errors["last"] = "Type a last name."
    same = find_employee(everyone, name)
    if first and last and same is not None and (employee is None or same.name != employee.name):
        errors["first"] = f"{name} already exists."
    return name


# ─── Saved timesheets ────────────────────────────────────────────────────────

def timesheet_file_name(name: str, pay_period: int, start: dt.date) -> str:
    """"Shawn_Evans_Timesheet_22_2026.pdf". The whole name, so people who share a last
    name don't replace each other's, and the year, because the numbers come round again."""

    words = [re.sub(r"[^\w-]", "", word) for word in name.split()]
    safe_name = "_".join(word[:1].upper() + word[1:] for word in words if word) or "Employee"
    return f"{safe_name}_Timesheet_{int(pay_period)}_{start.year}.pdf"


def old_timesheet_file_name(name: str, pay_period: int) -> str:
    """What version 1.1 and earlier called it, to recognize timesheets saved then."""

    _, last = split_name(name)
    safe_last = re.sub(r"[^\w-]", "", last) or "Employee"
    return f"{safe_last.capitalize()}_Timesheet_{int(pay_period)}.pdf"


def saved_timesheets(folder: Path) -> list[tuple[Path, float]]:
    """The PDFs in ``folder`` and when each was saved, newest first."""

    files = [(path, path.stat().st_mtime) for path in folder.glob("*.pdf") if path.is_file()]
    return sorted(files, key=lambda pair: pair[1], reverse=True)


def describe_timesheets(folder: Path, employees, pay_table, today: dt.date) -> list[dict]:
    """The saved PDFs with whose each one is and for which period, newest period first
    and files that can't be placed last.

    Names from version 1.1 and earlier hold only a last name and a period number,
    and numbers come round again every year, so for those a match also needs a save
    date near the period and exactly one employee with that file name.
    """

    sheets = [
        {"file": path.name, "version": int(saved), "owner": "", "range": "", "number": None}
        for path, saved in saved_timesheets(folder)
    ]
    owners: dict[str, list[tuple[str, int]]] = {}
    old_names = set()
    ranges = pay_table.get_pay_dict()
    for number in ranges:
        for employee in employees:
            name = timesheet_file_name(employee.name, number, ranges[number][0])
            old_name = old_timesheet_file_name(employee.name, number).casefold()
            old_names.add(old_name)
            for each in (name.casefold(), old_name):
                owners.setdefault(each, []).append((employee.name, number))
    for sheet in sheets:
        matches = owners.get(sheet["file"].casefold(), [])
        if not matches:
            continue
        start, end = ranges[matches[0][1]]
        days_apart = abs((dt.datetime.fromtimestamp(sheet["version"]) - start).days)
        if sheet["file"].casefold() in old_names and days_apart > 180:
            continue
        sheet["range"] = calendar_view.date_range(start.date(), end.date(), today.year)
        sheet["number"] = matches[0][1]
        if len(matches) == 1:
            sheet["owner"] = matches[0][0]

    def starts(sheet):
        return ranges[sheet["number"]][0] if sheet["number"] else dt.datetime.min

    return sorted(sheets, key=starts, reverse=True)


# ─── Pay periods ─────────────────────────────────────────────────────────────

def current_pay_period(pay_table, today: dt.date | None = None) -> int | None:
    """Return the pay period containing today, including its final day."""

    today = today or dt.date.today()
    for pay_period, (start, end) in sorted(pay_table.get_pay_dict().items()):
        if start.date() <= today <= end.date():
            return int(pay_period)
    return None


def period_view(pay_table, number: int, today: dt.date) -> dict:
    start, end = (day.date() for day in pay_table.get_pay_dict()[number])
    due = calendar_view.to_date(pay_table.due_date_string(number))
    return {
        "number": number,
        "start": start.isoformat(),
        "range": calendar_view.date_range(start, end, today.year),
        "due": calendar_view.day_date(pay_table.due_date_string(number), today.year),
        "daysLeft": (due - today).days if due else None,
    }


def still_due(pay_table, today: dt.date) -> dict | None:
    """The last pay period while its timesheet can still be handed in. It is due after
    the period ends, once the next has begun."""

    periods = pay_table.get_pay_dict()
    numbers = sorted(periods, key=lambda number: periods[number][0])
    current = current_pay_period(pay_table, today)
    if current is None or not numbers.index(current):
        return None
    last = period_view(pay_table, numbers[numbers.index(current) - 1], today)
    return last if last["daysLeft"] is not None and last["daysLeft"] >= 0 else None


def period_choices(pay_table, today: dt.date) -> list[dict]:
    """Every pay period, newest first."""

    current = current_pay_period(pay_table, today)
    periods = pay_table.get_pay_dict()

    def choice(number):
        # The list runs across years, so both dates always say their year.
        start, end = (day.date() for day in periods[number])
        return {
            **period_view(pay_table, number, today),
            "range": " to ".join(calendar_view.short_date(day, 0) for day in (start, end)),
            "due": calendar_view.day_date(pay_table.due_date_string(number), end.year),
            "now": number == current,
        }

    return [choice(number) for number in sorted(periods, key=lambda each: periods[each][0], reverse=True)]


_TYPED_DATE = re.compile(r"([0-9]{1,2})/([0-9]{0,2})(?:/([0-9]{4}))?")


def matching_periods(text: str, choices: list[dict]) -> list[dict]:
    """The choices that fit what is typed so far: a number, a date in it ("12/3") or a
    month. The same as ``matching`` in frontend/src/period.ts, which has no years."""

    typed = text.strip().removeprefix("#").casefold()
    date = _TYPED_DATE.fullmatch(typed)
    if not date:
        words = any(letter.isalpha() for letter in typed)
        return [
            choice for choice in choices
            if str(choice["number"]).startswith(typed) or (words and typed in choice["range"].casefold())
        ]
    month, day, year = (int(part) if part else None for part in date.groups())

    def holds(choice):
        start = dt.date.fromisoformat(choice["start"])
        days = (start + dt.timedelta(days=n) for n in range(DAYS_PER_PAY_PERIOD))
        return any(
            each.month == month and day in (None, each.day) and year in (None, each.year) for each in days
        )

    return [choice for choice in choices if holds(choice)]


# ─── The fourteen days of a timesheet ────────────────────────────────────────

@dataclass
class Day:
    index: int
    date: dt.datetime
    scheduled: tuple[tuple[str, str], ...]
    is_holiday: bool
    error: str = ""

    @property
    def name(self) -> str:
        return f"{self.date:%a}, {self.date:%b} {self.date.day}"

    @property
    def works_by_default(self) -> bool:
        return bool(self.scheduled) and not self.is_holiday


@dataclass
class Changes:
    """One timesheet's exceptions to the saved weekly schedule."""

    missed_days: set = field(default_factory=set)
    missed_split_shifts: dict = field(default_factory=dict)
    extra_days: dict = field(default_factory=dict)


@dataclass
class Summary:
    week_totals: list[float]
    total: float


def build_days(pay_table, schedule, pay_period: int) -> list[Day]:
    invalid_dates = set(pay_table.get_invalid_dates())
    return [
        Day(
            index=index,
            date=date,
            scheduled=tuple(tuple(segment) for segment in schedule[weekday_index(date)]),
            is_holiday=date in invalid_dates,
        )
        for index, date in enumerate(pay_table.get_period_dates(pay_period))
    ]


def apply_answers(days: list[Day], answers) -> Changes:
    """Read what the person said about each different day.

    ``answers`` is JSON from the browser: one entry per changed day, with "day"
    (0 to 13), "kind" ("missed", "part" or "custom"), and "skipped" or "times".
    A problem is written on its day, and a list that makes no sense at all raises
    ValidationError. Nothing about anyone's hours is ever guessed.
    """

    changes = Changes()
    if not isinstance(answers, list):
        raise ValidationError("The answers couldn't be read.")

    seen = set()
    for answer in answers:
        index = answer.get("day") if isinstance(answer, dict) else None
        if type(index) is not int or not 0 <= index < len(days):
            raise ValidationError("The answers couldn't be read.")
        day = days[index]
        if index in seen:
            day.error = "You gave two answers for this day. Pick one."
            continue
        seen.add(index)
        try:
            _apply_answer(day, answer, changes)
        except ValidationError as exc:
            day.error = str(exc)
    return changes


def _apply_answer(day: Day, answer: dict, changes: Changes) -> None:
    kind = answer.get("kind")

    if kind == "custom":
        times = answer.get("times")
        readable = isinstance(times, list) and len(times) == 4 and all(
            isinstance(time, str) for time in times
        )
        segments = parse_intervals(*times) if readable else ()
        if not segments:
            raise ValidationError("Enter the hours you worked on this day.")
        changes.extra_days[day.date] = segments

    elif kind in ("missed", "part") and not day.works_by_default:
        raise ValidationError("Nothing was scheduled on this day, so there is nothing to miss.")

    elif kind == "missed":
        changes.missed_days.add(day.date)

    elif kind == "part":
        skipped = answer.get("skipped")
        numbers = range(len(day.scheduled))
        if len(numbers) < 2 or not isinstance(skipped, list) or not skipped or not all(
            type(number) is int and number in numbers for number in skipped
        ):
            raise ValidationError("Pick which shift you missed.")
        changes.missed_split_shifts[day.date] = {day.scheduled[number] for number in skipped}

    else:
        raise ValidationError("Say what happened on this day.")


def worked_shifts(day: Day, changes: Changes) -> tuple[tuple[str, str], ...]:
    """The shifts that count on this day, exactly the way the PDF writer decides."""

    segments, worked = SheetWriter._segments_for_date(
        day.date,
        day.scheduled,
        {day.date} if day.is_holiday else set(),
        changes.missed_days,
        changes.missed_split_shifts,
        changes.extra_days,
    )
    return segments if worked else ()


def summarize(days: list[Day], changes: Changes) -> Summary:
    """Add up the hours exactly the way the PDF writer does."""

    week_hours = [[] for _ in range(max(1, -(-len(days) // DAYS_PER_WEEK)))]
    for day in days:
        week_hours[day.index // DAYS_PER_WEEK].append(day_hours(worked_shifts(day, changes)))
    week_totals = [add_hours(hours) for hours in week_hours]
    return Summary(week_totals, add_hours(week_totals))


def period_samples(pay_table) -> dict[str, str]:
    """This pay period (or the last one there is) both ways the PDF can print it."""
    periods = pay_table.get_pay_dict()
    number = current_pay_period(pay_table) or max(
        periods, key=lambda each: periods[each][0], default=None)
    if number is None:
        return {"dates": "22: 12/13/26 - 12/26/26", "number": "22"}
    return {
        "dates": pay_table.period_label(number, dates=True),
        "number": pay_table.period_label(number, dates=False),
    }


def generate_timesheet(
    template_pdf, employee, pay_period: int, pay_table, schedule_table, changes: Changes
) -> tuple[bytes, list[dict]]:
    """Fill in the PDF template. Returns the PDF, and what was drawn on the form."""

    schedule_table.add_missed_days(employee.name, set(changes.missed_days))
    schedule_table.add_missed_split_shifts(employee.name, changes.missed_split_shifts)
    schedule_table.add_extra_days(employee.name, changes.extra_days)

    first, last = split_name(employee.name)
    sheet = SheetWriter(
        str(template_pdf), last, first, int(pay_period), employee.emplid or "",
        pay_table=pay_table, schedule_table=schedule_table,
    )
    sheet.name = employee.name
    sheet.write_timesheet()
    start, _ = pay_table.get_pay_dict()[int(pay_period)]
    title = timesheet_file_name(employee.name, pay_period, start).removesuffix(".pdf")
    return sheet.to_bytes(title=title), sheet.marks()


class SaveError(Exception):
    """The timesheet was made, but its file couldn't be written."""


@dataclass
class Made:
    path: Path
    summary: Summary
    marks: list[dict]


def make_timesheet(
    db, pay_table, employee, pay_period: int, days: list[Day], changes: Changes,
    template_pdf, folder: Path,
) -> Made:
    """Make one timesheet and save it. Every way of making one ends here.

    Raises ValueError, DatabaseError or OSError when it can't be made, and
    SaveError when it can't be saved.
    """

    pdf, marks = generate_timesheet(
        template_pdf, employee, pay_period, pay_table, ScheduleTable(db, ensure_schema=False), changes
    )
    start, _ = pay_table.get_pay_dict()[pay_period]
    path = Path(folder) / timesheet_file_name(employee.name, pay_period, start)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(pdf)
    except OSError as exc:
        raise SaveError(
            f"Couldn't save {path.name}. If it's open in another program, close it and try again."
        ) from exc
    return Made(path, summarize(days, changes), marks)
