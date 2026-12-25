"""Flask back end for the Socks web app. Local use only: it listens on 127.0.0.1.

Everything under /api speaks JSON. Every other address serves the built React
app from web/dist (its source is in frontend/).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, abort, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from src import calendar_view, services
from src.constants.payroll import DEFAULT_PAY_RATE
from src.constants.schedule import WEEKDAYS
from src.objects.pay_table import PayTable
from src.objects.schedule_table import ScheduleTable
from src.utils import places, updates
from src.utils.files import write_over
from src.utils.database import (
    DatabaseError,
    SocksDatabase,
    ValidationError,
    add_hours,
    create_from_starter,
    parse_department,
    parse_dept_number,
    parse_extension,
    parse_name,
    parse_pay_period,
    parse_pay_rate,
    parse_year,
    read_starter,
)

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
    def headers(response):
        # Built files have a hash in their name, so they never go stale.
        if request.endpoint == "assets" and response.status_code == 200:
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            response.headers["Cache-Control"] = "no-store"
        # No other site may show Socks inside its own page and collect clicks on it.
        response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
        response.headers["X-Frame-Options"] = "DENY"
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
        return {
            "name": employee.name,
            "first": employee.first,
            "last": employee.last,
            "emplid": employee.emplid or "",
            "payRate": employee.pay_rate,
            "department": employee.department,
            "deptNumber": employee.dept_number,
            "extension": employee.extension,
            "hours": add_hours(
                round(services.shift_minutes(day) / 60, 2) for day in employee.schedule),
            "schedule": [services.shift_fields(segments) for segments in employee.schedule],
        }

    def _find_employee(everyone, name: str):
        employee = services.find_employee(everyone, name)
        if employee is None:
            abort(404, "That person isn't in Socks.")
        return employee

    # Pages name a pay period by its start date, since next year has the same numbers.

    def _period_view(pay_table: PayTable, period: str, today: dt.date) -> dict:
        start, end = (day.date() for day in pay_table.get_pay_dict()[period])
        due = calendar_view.to_date(pay_table.due_date_string(period))
        return {
            "number": pay_table.number(period),
            "start": period,
            "range": calendar_view.date_range(start, end, today.year),
            "due": _day_date(pay_table.due_date_string(period)),
            "daysLeft": (due - today).days if due else None,
        }

    def _valid_period(pay_table: PayTable, raw: str | None) -> str | None:
        return raw if raw and pay_table.has_pay_period(raw) else None

    # ── Home ─────────────────────────────────────────────────────────────────

    def _saved_timesheets(employees, pay_table: PayTable) -> list[dict]:
        """Every saved PDF, and whose it is and for which period when its name says so."""
        this_year = dt.date.today().year
        known = {
            services.timesheet_file_name(employee.file_name, pay_table.number(period), start).casefold():
                (employee.name, period, calendar_view.date_range(start.date(), end.date(), this_year))
            for period, (start, end) in pay_table.get_pay_dict().items()
            for employee in employees
        }
        sheets = []
        for path, _ in services.saved_timesheets(app.config["OUTPUT_DIR"]):
            owner, start, dates = known.get(path.name.casefold(), ("", None, ""))
            sheets.append({
                "file": path.name, "owner": owner, "range": dates, "start": start,
                "number": pay_table.number(start) if start else None,
            })
        return sheets

    @app.get("/api/home")
    def home():
        db = get_db()
        pay_table = load_pay_table(db)
        everyone = db.list_employees()
        today = dt.date.today()
        periods = sorted(pay_table.get_pay_dict())
        current = services.current_pay_period(pay_table, today)

        shown = _valid_period(pay_table, request.args.get("period")) or current
        period = still_due = None
        if shown is not None:
            period = _period_view(pay_table, shown, today)
            spot = periods.index(shown)
            # A period's timesheet is due after it ends, once the next has begun.
            if shown == current and spot:
                last = _period_view(pay_table, periods[spot - 1], today)
                if last["daysLeft"] is not None and last["daysLeft"] >= 0:
                    still_due = last

        return jsonify(
            employees=[_employee_json(employee) for employee in everyone],
            period=period,
            current=current,
            hasPeriods=bool(periods),
            stillDue=still_due,
        )

    def _update_json(release, reached: bool):
        released = updates.seen()
        return jsonify(
            current=updates.current(),
            latest=release.version if release else None,
            newest=released.version if updates.is_newer(released) else None,
            page=release.page if release else None,
            installs=places.INSTALLED,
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
        sheets = _saved_timesheets(db.list_employees(), load_pay_table(db))
        # The newest pay period first, and files that can't be placed last.
        sheets.sort(key=lambda sheet: sheet["start"] or "", reverse=True)
        return jsonify(timesheets=sheets)

    # ── Timesheet ────────────────────────────────────────────────────────────

    def _period_choices(pay_table: PayTable) -> list[dict]:
        """Every pay period, newest first."""
        today = dt.date.today()
        current = services.current_pay_period(pay_table, today)
        periods = pay_table.get_pay_dict()

        def choice(period):
            # The list runs across years, so both dates always say their year.
            start, end = (day.date() for day in periods[period])
            return {
                **_period_view(pay_table, period, today),
                "range": " to ".join(calendar_view.short_date(day, 0) for day in (start, end)),
                "due": _day_date(pay_table.due_date_string(period), end.year),
                "now": period == current,
            }

        return [choice(period) for period in sorted(periods, reverse=True)]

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
        period = (
            _valid_period(pay_table, raw_period) if raw_period
            else services.current_pay_period(pay_table)
        )
        days = services.build_days(pay_table, employee.schedule, period) if period else []
        return jsonify(
            employee=_employee_json(employee),
            period=_period_view(pay_table, period, dt.date.today()) if period else None,
            choices=_period_choices(pay_table),
            days=[_day_json(day) for day in days],
        )

    @app.post("/api/timesheet")
    def make_timesheet():
        data = _body()
        db = get_db()
        everyone = db.list_employees()
        employee = _find_employee(everyone, _text(data, "employee"))
        pay_table = load_pay_table(db)
        period = _valid_period(pay_table, _text(data, "period"))
        if period is None:
            abort(404, "That pay period hasn't been set up yet.")
        if data.get("changes") not in ("none", "some"):
            abort(400, "Say whether anything changed.")

        days = services.build_days(pay_table, employee.schedule, period)
        # "No, make my timesheet" ignores any answers left over behind it.
        changes = (
            services.Changes() if data["changes"] == "none"
            else services.apply_answers(days, data.get("answers"))
        )

        emplid_error = ""
        new_emplid = not employee.emplid
        if new_emplid:
            try:
                employee = replace(employee, emplid=services.unused_emplid(_text(data, "emplid"), everyone))
            except ValidationError as exc:
                emplid_error = str(exc)

        day_errors = {day.index: day.error for day in days if day.error}
        if emplid_error or day_errors:
            return jsonify(emplidError=emplid_error, dayErrors=day_errors), 422

        file_name = services.timesheet_file_name(
            employee.file_name,
            pay_table.number(period), pay_table.get_pay_dict()[period][0])
        try:
            pdf, marks, weeks, total = services.generate_timesheet(
                app.config["TEMPLATE_PDF"], employee, period, pay_table,
                ScheduleTable(db, ensure_schema=False), changes, file_name,
            )
        except (ValueError, DatabaseError, OSError) as exc:
            return jsonify(
                error=f"Couldn't make the timesheet. {exc}",
                fixSchedule=isinstance(exc, ValidationError),
            ), 500

        try:
            app.config["OUTPUT_DIR"].mkdir(parents=True, exist_ok=True)
            write_over(app.config["OUTPUT_DIR"] / file_name, pdf)
        except OSError:
            abort(500, f"Couldn't save {file_name}. If it's open in another program, "
                       "close it and try again.")
        # Last, so a mistyped one can still be corrected when the timesheet couldn't be made.
        if new_emplid:
            db.set_employee_emplid(employee.name, employee.emplid)

        return jsonify(
            employee=employee.name,
            period=_period_view(pay_table, period, dt.date.today()),
            total=total,
            weeks=weeks,
            payday=_day_date(pay_table.pay_date_string(period)),
            file=file_name,
            marks=marks,
        )

    @app.get("/timesheets/<path:file_name>")
    def timesheet_file(file_name: str):
        return _send(
            app.config["OUTPUT_DIR"], file_name,
            as_attachment=request.args.get("download") == "1",
        )

    @app.post("/api/timesheets/delete")
    def delete_timesheet():
        file_name = _body().get("file")
        # Only delete a PDF that is listed directly in the output folder, so a
        # crafted name can never reach anything outside it.
        if file_name not in [path.name for path, _ in services.saved_timesheets(app.config["OUTPUT_DIR"])]:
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

        # What was saved before there were limits can stay.
        kept = _employee_json(employee) if employee else {}

        def check(key, parse):
            text = _text(data, key)
            if text and text == kept.get(key):
                values[key] = text
                return
            try:
                values[key] = parse(text)
            except ValidationError as exc:
                errors[key] = str(exc)

        others = [other for other in everyone if other is not employee]

        if employee is not None and not employee.emplid and not _text(data, "emplid"):
            values["emplid"] = None  # saved without one, and can stay that way
        else:
            check("emplid", lambda text: services.unused_emplid(text, others))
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

    def _read_name(data: dict, everyone, errors: dict, employee=None) -> tuple[str, str]:
        """The whole name, and which part of it is the last name."""
        first, last = _text(data, "first"), _text(data, "last")
        name = f"{first} {last}".strip()
        kept = (employee.first, employee.last) if employee else (None, None)
        for which, text, before in zip(("first", "last"), (first, last), kept):
            if text == before:
                continue  # even an older, longer one, or a name saved as a single word
            try:
                parse_name(text, which)
            except ValidationError as exc:
                errors[which] = str(exc)
        if first and last and services.find_employee(everyone, name) not in (None, employee):
            errors["first"] = f"{name} already exists."
        return name, last

    @app.post("/api/employees/add")
    def create_employee():
        data = _body()
        db = get_db()
        everyone = db.list_employees()
        values, errors, day_errors = _read_employee(data, everyone)

        name, last = _read_name(data, everyone, errors)

        if not errors and not day_errors:
            try:
                db.create_employee(
                    name, values["schedule"], values["emplid"], values["payRate"],
                    values["department"], values["deptNumber"], values["extension"], last,
                    services.names_on_timesheets(app.config["OUTPUT_DIR"]),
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
        new_name, last = _read_name(data, everyone, errors, employee)

        if not errors and not day_errors:
            try:
                db.update_employee(
                    employee.name, new_name, values["schedule"], values["emplid"], values["payRate"],
                    values["department"], values["deptNumber"], values["extension"], last,
                    services.names_on_timesheets(app.config["OUTPUT_DIR"]),
                )
            except DatabaseError as exc:
                errors["emplid" if str(exc).startswith("EMPLID") else "first"] = str(exc)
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

    def backup_pay_periods() -> list:
        return read_starter(app.config["STARTER_DB_PATH"], SocksDatabase.list_pay_periods)

    def backup_days_off() -> list:
        return read_starter(app.config["STARTER_DB_PATH"], SocksDatabase.list_invalid_dates)

    @app.get("/api/pay-periods")
    def pay_periods():
        db = get_db()
        periods = db.list_pay_periods()
        return jsonify(
            rows=calendar_view.period_rows(periods, services.current_pay_period(load_pay_table(db))),
            years=sorted({p.start_date[-4:] for p in periods if p.start_date[-4:] == p.end_date[-4:]}),
            missing=len(db.missing_pay_periods(backup_pay_periods())),
            next=calendar_view.next_period_defaults(periods),
        )

    def _pay_period_error(error: Exception):
        """The message, and which field it is about, from how it starts."""
        starts = {"Pay period": "number", "Start date": "start", "Due date": "due", "Payday": "pay"}
        field = next((key for text, key in starts.items() if str(error).startswith(text)), "")
        return jsonify(error=str(error), field=field), 422

    def _pay_period_dates(data: dict) -> tuple[str, str, str]:
        return (
            services.date_from_input(_text(data, "start"), "Start date"),
            services.date_from_input(_text(data, "due"), "Due date"),
            services.date_from_input(_text(data, "pay"), "Payday"),
        )

    def _saved_period(data: dict) -> str:
        return services.date_from_input(_text(data, "period"), "The pay period")

    @app.post("/api/pay-periods/add")
    def add_pay_period():
        data = _body()
        try:
            number = parse_pay_period(_text(data, "number"))
            get_db().create_pay_period(number, *_pay_period_dates(data))
        except DatabaseError as exc:
            return _pay_period_error(exc)
        return jsonify(message=f"Pay period {number} added.")

    @app.post("/api/pay-periods/edit")
    def update_pay_period():
        data = _body()
        try:
            get_db().update_pay_period(_saved_period(data), *_pay_period_dates(data))
        except DatabaseError as exc:
            return _pay_period_error(exc)
        return jsonify(message="Saved.")

    @app.post("/api/pay-periods/delete")
    def delete_pay_period():
        number = get_db().delete_pay_period(_saved_period(_body()))
        return jsonify(message=f"Pay period {number} deleted.")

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
