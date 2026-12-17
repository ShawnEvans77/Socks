"""Flask back end for the Socks web app. Local use only: it listens on 127.0.0.1.

Everything under /api speaks JSON. Every other address serves the built React
app from web/dist (its source is in frontend/).
"""

from __future__ import annotations

import datetime as dt
import time
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, abort, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from src.constants import guide
from src.constants.payroll import DEFAULT_PAY_RATE
from src.constants.schedule import WEEKDAYS
from src.objects.pay_table import PayTable
from src.objects.schedule_table import ScheduleTable
from src.utils import places, updates
from src.utils.database import (
    DatabaseError,
    SocksDatabase,
    ValidationError,
    create_from_starter,
    parse_department,
    parse_dept_number,
    parse_emplid,
    parse_extension,
    parse_pay_period,
    parse_pay_rate,
    parse_year,
    read_starter,
)

from . import calendar_view, services

DIST = Path(__file__).resolve().parent / "dist"
# Named here because looking a type up makes Windows read the whole registry,
# which is slow and can even call a .js file plain text.
_FILE_TYPES = {
    ".html": "text/html",
    ".js": "text/javascript",
    ".css": "text/css",
    ".svg": "image/svg+xml",
    ".webp": "image/webp",
    ".woff2": "font/woff2",
    ".pdf": "application/pdf",
}
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
_FIRST_PERIOD = guide.PeriodLength.first_period.value
_LAST_PERIOD = guide.PeriodLength.last_period.value


def _day_date(value: str, known_year: int | None = None) -> str:
    """"Mon, Dec 14" from a stored date, with the year when it isn't the known one (this year)."""
    date = calendar_view.to_date(value)
    if date is None:
        return value
    return f"{date:%a}, {calendar_view.short_date(date, known_year or dt.date.today().year)}"


def _body() -> dict:
    """The JSON object a request sent. Anything else is refused."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400, "That request couldn't be read.")
    return data


def _text(data: dict, key: str) -> str:
    value = data.get(key)
    return " ".join(value.split()) if isinstance(value, str) else ""


def _send(folder: Path, file_name: str, **options):
    file_type = _FILE_TYPES.get(Path(file_name).suffix.lower())
    return send_from_directory(folder, file_name, mimetype=file_type, **options)


def _count(number: int, thing: str) -> str:
    return f"{number} {thing}{'' if number == 1 else 's'}"


def create_app(
    database_path: str | Path | None = None,
    template_pdf: str | Path | None = None,
    output_dir: str | Path | None = None,
    starter_path: str | Path | None = None,
) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.json.sort_keys = False
    app.config["DB_PATH"] = str(database_path or places.database())
    app.config["TEMPLATE_PDF"] = Path(template_pdf or places.template_pdf())
    app.config["OUTPUT_DIR"] = Path(output_dir or places.timesheets())
    app.config["STARTER_DB_PATH"] = Path(starter_path or places.starter_database())

    # First run: start from the shipped pay periods and days off.
    create_from_starter(app.config["DB_PATH"], app.config["STARTER_DB_PATH"])
    SocksDatabase(app.config["DB_PATH"]).ensure_schema()
    updates.check_soon()

    def get_db() -> SocksDatabase:
        return SocksDatabase(app.config["DB_PATH"])

    def load_pay_table(db: SocksDatabase) -> PayTable:
        return PayTable(db, ensure_schema=False)

    # ── Safety: this app is for this computer only ───────────────────────────

    @app.before_request
    def local_requests_only():
        if urlsplit(f"//{request.host}").hostname not in _LOCAL_HOSTS:
            abort(403, "Socks only works on this computer.")
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("Origin")
            if origin and urlsplit(origin).netloc != request.host:
                abort(403, "Socks only takes changes from its own pages.")

    @app.after_request
    def caching(response):
        # Built files have a hash in their name, so they never go stale.
        if request.endpoint == "assets" and response.status_code == 200:
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(HTTPException)
    def http_problem(error):
        return jsonify(error=error.description), error.code

    @app.errorhandler(DatabaseError)
    def database_problem(error):
        return jsonify(error=str(error)), 400

    # ── The React app ────────────────────────────────────────────────────────

    @app.get("/assets/<path:file_name>")
    def assets(file_name: str):
        return _send(DIST / "assets", file_name)

    @app.get("/api/<path:_rest>")
    def no_such_api(_rest: str):
        abort(404, "There's nothing here.")

    @app.get("/")
    @app.get("/<path:_page>")
    def react_app(_page: str = ""):
        if not (DIST / "index.html").is_file():
            abort(500, "The web app isn't built. Run: npm --prefix frontend run build")
        return _send(DIST, "index.html")

    # ── Shared pieces ────────────────────────────────────────────────────────

    def _employee_json(employee) -> dict:
        minutes = sum(services.shift_minutes(segments) for segments in employee.schedule)
        first, last = services.split_name(employee.name)
        return {
            "name": employee.name,
            "first": first,
            "last": last,
            "emplid": employee.emplid or "",
            "payRate": employee.pay_rate,
            "department": employee.department,
            "deptNumber": employee.dept_number,
            "extension": employee.extension,
            "hours": round(minutes / 60, 2),
            "schedule": [services.shift_fields(segments) for segments in employee.schedule],
        }

    def _find_employee(everyone, name: str):
        employee = services.find_employee(everyone, name)
        if employee is None:
            abort(404, "That person isn't in Socks.")
        return employee

    def _period_view(pay_table: PayTable, number: int, today: dt.date) -> dict:
        start, end = (day.date() for day in pay_table.get_pay_dict()[number])
        due = calendar_view.to_date(pay_table.due_date_string(number))
        return {
            "number": number,
            "start": start.isoformat(),
            "range": calendar_view.date_range(start, end, today.year),
            "due": _day_date(pay_table.due_date_string(number)),
            "daysLeft": (due - today).days if due else None,
        }

    def _valid_period(pay_table: PayTable, raw: str | None) -> int | None:
        raw = (raw or "").strip()
        if raw.isascii() and raw.isdigit() and pay_table.has_pay_period(raw):
            return int(raw)
        return None

    # ── Home ─────────────────────────────────────────────────────────────────

    def saved_timesheets() -> list[dict]:
        folder = app.config["OUTPUT_DIR"]
        if not folder.is_dir():
            return []
        files = [(path.name, path.stat().st_mtime) for path in folder.glob("*.pdf") if path.is_file()]
        return [
            {"file": name, "version": int(saved)}
            for name, saved in sorted(files, key=lambda pair: pair[1], reverse=True)
        ]

    def _describe_saved(sheets: list[dict], employees, pay_table: PayTable, today: dt.date):
        """Work out whose timesheet each saved PDF is, and for which period.

        Names from version 1.1 and earlier hold only a last name and a period number,
        and numbers come round again every year, so for those a match also needs a save
        date near the period and exactly one employee with that file name.
        """
        owners: dict[str, list[tuple[str, int]]] = {}
        old_names = set()
        ranges = pay_table.get_pay_dict()
        for number in ranges:
            for employee in employees:
                name = services.timesheet_file_name(employee.name, number, ranges[number][0])
                old_name = services.old_timesheet_file_name(employee.name, number).casefold()
                old_names.add(old_name)
                for each in (name.casefold(), old_name):
                    owners.setdefault(each, []).append((employee.name, number))
        for sheet in sheets:
            sheet["owner"], sheet["range"], sheet["number"] = "", "", None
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
        return sheets

    @app.get("/api/home")
    def home():
        db = get_db()
        pay_table = load_pay_table(db)
        everyone = db.list_employees()
        today = dt.date.today()
        periods = pay_table.get_pay_dict()
        numbers = sorted(periods, key=lambda number: periods[number][0])
        current = services.current_pay_period(pay_table, today)

        shown = _valid_period(pay_table, request.args.get("period")) or current
        period = still_due = None
        if shown is not None:
            period = _period_view(pay_table, shown, today)
            spot = numbers.index(shown)
            # A period's timesheet is due after it ends, once the next has begun.
            if shown == current and spot:
                last = _period_view(pay_table, numbers[spot - 1], today)
                if last["daysLeft"] is not None and last["daysLeft"] >= 0:
                    still_due = last

        return jsonify(
            employees=[_employee_json(employee) for employee in everyone],
            period=period,
            current=current,
            hasPeriods=bool(numbers),
            stillDue=still_due,
        )

    def _update_json(release, reached: bool):
        released = updates.seen()
        return jsonify(
            current=updates.current(),
            latest=release.version if release else None,
            page=release.page if release else None,
            released=released.version if released else None,
            notes=list(released.notes) if released else [],
            reached=reached,
        )

    @app.get("/api/update")
    def update():
        # Without internet this is just "nothing newer".
        release = updates.newer()
        return _update_json(release, updates.seen() is not None)

    @app.post("/api/update/check")
    def check_for_update():
        latest = updates.check_now()
        return _update_json(latest if updates.offers(latest) else None, latest is not None)

    # ── Settings ─────────────────────────────────────────────────────────────

    @app.get("/api/settings")
    def settings():
        pay_table = load_pay_table(get_db())
        return jsonify(periodDates=pay_table.prints_dates, samples=services.period_samples(pay_table))

    @app.post("/api/settings")
    def save_settings():
        dates = _body().get("periodDates")
        if not isinstance(dates, bool):
            abort(400, "Choose how the pay period prints.")
        get_db().set_prints_period_dates(dates)
        return jsonify(periodDates=dates)

    @app.get("/api/timesheets")
    def timesheets():
        db = get_db()
        pay_table = load_pay_table(db)
        sheets = _describe_saved(
            saved_timesheets(), db.list_employees(), pay_table, dt.date.today())
        # The newest pay period first, and files that can't be placed last.
        starts = {number: start for number, (start, _end) in pay_table.get_pay_dict().items()}
        sheets.sort(key=lambda sheet: starts.get(sheet["number"], dt.datetime.min), reverse=True)
        return jsonify(timesheets=sheets)

    # ── Timesheet ────────────────────────────────────────────────────────────

    def _period_choices(pay_table: PayTable) -> dict:
        """The periods around today as big choices, then every period, newest first."""
        today = dt.date.today()
        current = services.current_pay_period(pay_table, today)
        periods = pay_table.get_pay_dict()
        numbers = sorted(periods, key=lambda number: periods[number][0])
        ended = sum(periods[number][1].date() < today for number in numbers)
        near = numbers[max(0, ended - 1):ended + (2 if current else 1)]

        def choice(number):
            # The list runs across years, so both dates always say their year.
            start, end = (day.date() for day in periods[number])
            return {
                **_period_view(pay_table, number, today),
                "range": " to ".join(calendar_view.short_date(day, 0) for day in (start, end)),
                "due": _day_date(pay_table.due_date_string(number), end.year),
                "now": number == current,
            }

        return {
            "near": [choice(number) for number in near],
            "all": [choice(number) for number in reversed(numbers)] if len(numbers) > len(near) else [],
        }

    def _day_json(day: services.Day) -> dict:
        works = day.works_by_default
        return {
            "name": day.name,
            "date": day.date.date().isoformat(),
            "rest": "worked" if works else "closed" if day.is_holiday else "off",
            "shifts": [
                {
                    "text": services.format_shifts([segment]),
                    "minutes": services.shift_minutes([segment]),
                }
                for segment in day.scheduled
            ] if works else [],
            "times": services.shift_fields(day.scheduled if works else ()),
        }

    @app.get("/api/timesheet")
    def timesheet():
        db = get_db()
        employee = _find_employee(db.list_employees(), request.args.get("employee", ""))
        pay_table = load_pay_table(db)
        raw_period = request.args.get("period")
        number = (
            _valid_period(pay_table, raw_period) if raw_period
            else services.current_pay_period(pay_table)
        )
        days = services.build_days(pay_table, employee.schedule, number) if number else []
        return jsonify(
            employee=_employee_json(employee),
            period=_period_view(pay_table, number, dt.date.today()) if number else None,
            choices=_period_choices(pay_table),
            days=[_day_json(day) for day in days],
        )

    @app.post("/api/timesheet")
    def make_timesheet():
        data = _body()
        db = get_db()
        employee = _find_employee(db.list_employees(), _text(data, "employee"))
        pay_table = load_pay_table(db)
        number = _valid_period(pay_table, _text(data, "period"))
        if number is None:
            abort(404, "That pay period hasn't been set up yet.")
        if data.get("changes") not in ("none", "some"):
            abort(400, "Say whether anything changed.")

        days = services.build_days(pay_table, employee.schedule, number)
        # "No, make my timesheet" ignores any answers left over behind it.
        changes = (
            services.Changes() if data["changes"] == "none"
            else services.apply_answers(days, data.get("answers"))
        )

        schedule_table = ScheduleTable(db, ensure_schema=False)
        emplid_error = ""
        if not employee.emplid:
            try:
                schedule_table.set_emplid(employee.name, _text(data, "emplid"))
            except DatabaseError as exc:
                emplid_error = str(exc)
            else:
                employee = _find_employee(db.list_employees(), employee.name)

        day_errors = {day.index: day.error for day in days if day.error}
        if emplid_error or day_errors:
            return jsonify(emplidError=emplid_error, dayErrors=day_errors), 422

        file_name = services.timesheet_file_name(
            employee.name, number, pay_table.get_pay_dict()[number][0])
        try:
            pdf, marks = services.generate_timesheet(
                app.config["TEMPLATE_PDF"], employee, number, pay_table, schedule_table, changes,
            )
        except (ValueError, DatabaseError, OSError) as exc:
            return jsonify(
                error=f"Couldn't make the timesheet. {exc}",
                fixSchedule=isinstance(exc, ValidationError),
            ), 500

        try:
            app.config["OUTPUT_DIR"].mkdir(parents=True, exist_ok=True)
            (app.config["OUTPUT_DIR"] / file_name).write_bytes(pdf)
        except OSError:
            abort(500, f"Couldn't save {file_name}. If it's open in another program, "
                       "close it and try again.")

        summary = services.summarize(days, changes)
        return jsonify(
            employee=employee.name,
            period=_period_view(pay_table, number, dt.date.today()),
            total=summary.total,
            weeks=summary.week_totals,
            payday=_day_date(pay_table.pay_date_string(number)),
            file=file_name,
            version=int(time.time()),
            marks=marks,
        )

    @app.get("/timesheets/<path:file_name>")
    def timesheet_file(file_name: str):
        return _send(
            app.config["OUTPUT_DIR"], file_name,
            as_attachment=request.args.get("download") == "1", max_age=0,
        )

    @app.post("/api/timesheets/delete")
    def delete_timesheet():
        file_name = _body().get("file")
        # Only delete a PDF that is listed directly in the output folder, so a
        # crafted name can never reach anything outside it.
        if file_name not in [sheet["file"] for sheet in saved_timesheets()]:
            abort(404, "That timesheet doesn't exist anymore.")
        try:
            (app.config["OUTPUT_DIR"] / file_name).unlink()
        except OSError:
            abort(500, f"Couldn't delete {file_name}. If it's open in another program, "
                       "close it and try again.")
        return jsonify(message="Timesheet deleted.")

    # ── Employees ────────────────────────────────────────────────────────────

    @app.get("/api/employees")
    def employees():
        everyone = get_db().list_employees()
        department = services.department_defaults(everyone)
        return jsonify(
            employees=[_employee_json(employee) for employee in everyone],
            defaults={
                "payRate": DEFAULT_PAY_RATE,
                "department": department["department"],
                "deptNumber": department["dept_number"],
                "extension": department["extension"],
            },
        )

    def _read_employee(data: dict, everyone, employee=None):
        """Check every field at once. Returns (values, errors, day_errors)."""
        values, errors, day_errors = {"schedule": []}, {}, {}

        def check(key, parse):
            try:
                values[key] = parse(_text(data, key))
            except ValidationError as exc:
                errors[key] = str(exc)

        if employee is not None and not employee.emplid and not _text(data, "emplid"):
            values["emplid"] = employee.emplid  # saved without one, and can stay that way
        else:
            check("emplid", parse_emplid)
            if any(
                other.emplid == values.get("emplid")
                for other in everyone if other.emplid and other is not employee
            ):
                errors["emplid"] = (
                    f"EMPLID {values['emplid']} is already assigned to another employee."
                )
        check("payRate", parse_pay_rate)
        check("department", parse_department)
        check("deptNumber", parse_dept_number)
        check("extension", parse_extension)

        rows = data.get("schedule")
        if not isinstance(rows, list) or len(rows) != len(WEEKDAYS) or not all(
            isinstance(row, list) and len(row) == 4 and all(isinstance(text, str) for text in row)
            for row in rows
        ):
            abort(400, "The schedule couldn't be read.")
        for weekday, row in enumerate(rows):
            try:
                values["schedule"].append(services.parse_intervals(*row))
            except ValidationError as exc:
                day_errors[weekday] = str(exc)
        return values, errors, day_errors

    def _read_name(data: dict, everyone, errors: dict, employee=None) -> str:
        first, last = _text(data, "first"), _text(data, "last")
        name = " ".join(f"{first} {last}".split())
        if employee is not None and name == employee.name:
            return name  # unchanged, even if it was saved as a single word
        if not first:
            errors["first"] = "Type a first name."
        if not last:
            errors["last"] = "Type a last name."
        if first and last and services.find_employee(everyone, name) not in (None, employee):
            errors["first"] = f"{name} already exists."
        return name

    @app.post("/api/employees/add")
    def create_employee():
        data = _body()
        db = get_db()
        everyone = db.list_employees()
        values, errors, day_errors = _read_employee(data, everyone)

        name = _read_name(data, everyone, errors)

        if not errors and not day_errors:
            try:
                db.create_employee(
                    name, values["schedule"], values["emplid"], values["payRate"],
                    values["department"], values["deptNumber"], values["extension"],
                )
            except DatabaseError as exc:
                errors["first"] = str(exc)
        if errors or day_errors:
            return jsonify(errors=errors, dayErrors=day_errors), 422
        return jsonify(message=f"{name} added.")

    @app.post("/api/employees/edit")
    def update_employee():
        data = _body()
        db = get_db()
        everyone = db.list_employees()
        employee = _find_employee(everyone, _text(data, "name"))
        values, errors, day_errors = _read_employee(data, everyone, employee)
        new_name = _read_name(data, everyone, errors, employee)

        if not errors and not day_errors:
            try:
                if values["emplid"] != employee.emplid:
                    db.set_employee_emplid(employee.name, values["emplid"])
                if values["payRate"] != employee.pay_rate:
                    db.set_employee_pay_rate(employee.name, values["payRate"])
                if values["department"] != employee.department:
                    db.set_employee_department(employee.name, values["department"])
                if values["deptNumber"] != employee.dept_number:
                    db.set_employee_dept_number(employee.name, values["deptNumber"])
                if values["extension"] != employee.extension:
                    db.set_employee_extension(employee.name, values["extension"])
                for weekday, segments in enumerate(values["schedule"]):
                    if tuple(segments) != tuple(employee.schedule[weekday]):
                        db.set_employee_schedule(employee.name, weekday, segments)
                if new_name != employee.name:
                    db.rename_employee(employee.name, new_name)
            except DatabaseError as exc:
                errors["emplid"] = str(exc)
        if errors or day_errors:
            return jsonify(errors=errors, dayErrors=day_errors), 422
        return jsonify(message="Saved.")

    @app.post("/api/employees/delete")
    def delete_employee():
        db = get_db()
        employee = _find_employee(db.list_employees(), _text(_body(), "name"))
        db.delete_employee(employee.name)
        return jsonify(message=f"{employee.name} deleted.")

    # ── Pay periods ──────────────────────────────────────────────────────────

    def from_backup(read) -> list:
        return read_starter(app.config["STARTER_DB_PATH"], read)

    def backup_pay_periods() -> list:
        return from_backup(SocksDatabase.list_pay_periods)

    def backup_days_off() -> list:
        return from_backup(SocksDatabase.list_invalid_dates)

    @app.get("/api/pay-periods")
    def pay_periods():
        db = get_db()
        periods = db.list_pay_periods()
        years = sorted({p.start_date[-4:] for p in periods} | {p.end_date[-4:] for p in periods})
        return jsonify(
            rows=calendar_view.period_rows(periods, services.current_pay_period(load_pay_table(db))),
            years=[year for year in years if db.count_pay_periods_in_year(year) > 0],
            missing=len(db.missing_pay_periods(backup_pay_periods())),
            next=calendar_view.next_period_defaults(periods, _FIRST_PERIOD, _LAST_PERIOD),
        )

    def _pay_period_error(error: Exception):
        """The message, and which field it is about, from how it starts."""
        starts = {"Pay period": "period", "Start date": "start", "Due date": "due", "Payday": "pay"}
        field = next((key for text, key in starts.items() if str(error).startswith(text)), "")
        return jsonify(error=str(error), field=field), 422

    def _pay_period_dates(data: dict) -> tuple[str, str, str]:
        return (
            services.date_from_input(_text(data, "start"), "Start date"),
            services.date_from_input(_text(data, "due"), "Due date"),
            services.date_from_input(_text(data, "pay"), "Payday"),
        )

    @app.post("/api/pay-periods/add")
    def add_pay_period():
        data = _body()
        try:
            period = parse_pay_period(_text(data, "period"))
            get_db().create_pay_period(period, *_pay_period_dates(data))
        except DatabaseError as exc:
            return _pay_period_error(exc)
        return jsonify(message=f"Pay period {period} added.")

    @app.post("/api/pay-periods/edit")
    def update_pay_period():
        data = _body()
        try:
            get_db().update_pay_period(_text(data, "period"), *_pay_period_dates(data))
        except DatabaseError as exc:
            return _pay_period_error(exc)
        return jsonify(message="Saved.")

    @app.post("/api/pay-periods/delete")
    def delete_pay_period():
        period = _text(_body(), "period")
        get_db().delete_pay_period(period)
        return jsonify(message=f"Pay period {period} deleted.")

    @app.post("/api/pay-periods/restore")
    def restore_pay_periods():
        restored = get_db().restore_pay_periods(backup_pay_periods())
        return jsonify(message=f"Restored {_count(len(restored), 'pay period')}.")

    @app.post("/api/pay-periods/delete-year")
    def delete_pay_period_year():
        data = _body()
        if data.get("confirm") is not True:
            abort(400, "Confirm before deleting a whole year.")
        year = parse_year(_text(data, "year"))
        count = get_db().delete_pay_periods_in_year(year)
        return jsonify(message=f"Deleted {_count(count, 'pay period')} from {year}.")

    # ── Days off (invalid dates) ─────────────────────────────────────────────

    @app.get("/api/days-off")
    def days_off():
        db = get_db()

        def iso(dates):
            return sorted(date.isoformat() for date in map(calendar_view.to_date, dates) if date)

        return jsonify(
            dates=iso(db.list_invalid_dates()),
            missing=iso(db.missing_invalid_dates(backup_days_off())),
        )

    @app.post("/api/days-off/add")
    def add_day_off():
        added = get_db().create_invalid_date(services.date_from_input(_text(_body(), "date")))
        return jsonify(message=f"{_day_date(added)} is a day off.")

    @app.post("/api/days-off/delete")
    def delete_day_off():
        date = services.date_from_input(_text(_body(), "date"))
        get_db().delete_invalid_date(date)
        return jsonify(message=f"{_day_date(date)} is not a day off anymore.")

    @app.post("/api/days-off/restore")
    def restore_days_off():
        restored = get_db().restore_invalid_dates(backup_days_off())
        return jsonify(message=f"Restored {_count(len(restored), 'day')} off.")

    @app.post("/api/days-off/delete-year")
    def delete_day_off_year():
        year = parse_year(_text(_body(), "year"))
        count = get_db().delete_invalid_dates_in_year(year)
        return jsonify(message=f"Deleted {_count(count, 'day')} off from {year}.")

    return app
