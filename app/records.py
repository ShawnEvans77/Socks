"""Everything saved: employees, pay periods, days off and the PDFs."""

from __future__ import annotations

import datetime as dt
import re

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.widgets import Static

from src import calendar_view, services
from src.constants.payroll import DEFAULT_PAY_RATE, FIRST_PAY_PERIOD, LAST_PAY_PERIOD
from src.constants.schedule import DAYS_PER_PAY_PERIOD, WEEKDAYS
from src.utils import places
from src.utils.database import DatabaseError, SocksDatabase, day_hours, parse_pay_period, read_starter

from .parts import Choice, Confirm, Field, Form, Page, Picker
from .timesheet import hours_text, period_lines, read_day


def count(number: int, thing: str) -> str:
    return f"{number} {thing}{'' if number == 1 else 's'}"


class Records(Page):
    """A title over a list that can be searched."""

    title_text = ""
    hint = ""

    def body(self) -> ComposeResult:
        yield Static(self.title_text, classes="title")
        yield Picker(self.find, self.hint)

    def find(self, text: str) -> list[Choice]:
        raise NotImplementedError

    def open(self, id: str) -> None:
        raise NotImplementedError

    @on(Picker.Picked)
    def _picked(self, event: Picker.Picked) -> None:
        self.open(event.choice.id)

    def reload(self, message: str | None = None) -> None:
        """After something was saved. ``message`` is None when nothing was."""
        if message:
            self.say(message)
            self.query_one(Picker).clear()
        self.query_one(Picker).reload()

    def sure(self, title: str, then, note: str = "This can't be undone.") -> None:
        def answered(yes: bool | None) -> None:
            if yes:
                try:
                    self.reload(then())
                except DatabaseError as exc:
                    self.complain(str(exc))
                    self.reload()

        self.app.push_screen(Confirm(title, note), answered)


def starter(read) -> list:
    return read_starter(places.starter_database(), read)


def fits(text: str, *words: str) -> bool:
    return all(part in " ".join(words).casefold() for part in text.casefold().split())


# ─── Employees ───────────────────────────────────────────────────────────────

class Employees(Records):
    title_text = "employees"
    hint = "a name"

    def find(self, text: str) -> list[Choice]:
        choices = [
            Choice(f"is {person.name}", person.name, _week(person))
            for person in self.app.db.list_employees() if fits(text, person.name)
        ]
        return choices + ([Choice("add", "+ add employee")] if fits(text, "add employee") or not choices else [])

    def open(self, id: str) -> None:
        name = id.removeprefix("is ") if id != "add" else None
        self.app.push_screen(EmployeeForm(name), self.reload)


def _week(person) -> str:
    hours = round(sum(services.shift_minutes(shifts) for shifts in person.schedule) / 60, 2)
    return f"{hours:g} a week"


class EmployeeForm(Form):
    """Someone's details and week. Adding and editing are the same form."""

    def __init__(self, name: str | None = None, typed: str = ""):
        super().__init__()
        self._name, self._typed = name, typed

    @property
    def can_delete(self) -> bool:
        return self._name is not None

    @property
    def title_text(self) -> str:
        return self._name or "add employee"

    def fields(self) -> ComposeResult:
        everyone = self.app.db.list_employees()
        person = services.find_employee(everyone, self._name or "")
        if person:
            first, last = services.split_name(person.name)
            rest = (person.emplid or "", person.pay_rate, person.department, person.dept_number, person.extension)
        else:
            first, _, last = self._typed.partition(" ")
            department = services.department_defaults(everyone)
            rest = ("", DEFAULT_PAY_RATE, department["department"], department["dept_number"], department["extension"])
        labels = ("EMPLID", "Hourly pay", "Department", "Dept number", "Extension")
        keys = ("emplid", "payRate", "department", "deptNumber", "extension")
        yield Field("first", "First name", first)
        yield Field("last", "Last name", last)
        for key, label, value in zip(keys, labels, rest):
            yield Field(key, label, value)
        for weekday, name in enumerate(WEEKDAYS):
            shifts = person.schedule[weekday] if person else ()
            yield Field(f"day{weekday}", name, services.format_shifts(shifts), _day_note, _tidy)

    def action_save(self) -> None:
        values, week, wrong = self.values(), [], {}
        for weekday in range(len(WEEKDAYS)):
            shifts, problem = read_day(values[f"day{weekday}"])
            week.append(services.shift_fields(shifts))
            if problem:
                wrong[f"day{weekday}"] = problem
        db = self.app.db
        person = services.find_employee(db.list_employees(), self._name or "")
        if wrong:  # nothing is saved, so the other fields wait for the next try
            self.show_wrong(wrong)
            return
        name, errors, day_errors = services.save_employee(db, {**values, "schedule": week}, person)
        if errors or day_errors:
            self.show_wrong({**errors, **{f"day{weekday}": text for weekday, text in day_errors.items()}})
            return
        self.dismiss("Saved." if person else f"{name} added.")

    def action_delete(self) -> None:
        def answered(yes: bool | None) -> None:
            if yes:
                self.app.db.delete_employee(self._name)
                self.dismiss(f"{self._name} deleted.")

        self.app.push_screen(
            Confirm(f"Delete {self._name}?", "This can't be undone. Saved timesheets stay."), answered)


def _day_note(text: str) -> str:
    if not text.strip():
        return "off"
    shifts, _ = read_day(text)
    if not shifts:
        return ""
    # What was typed, once it is understood. After that only the hours are news.
    return hours_text(day_hours(shifts)) if _tidy(text) == text else services.format_shifts(shifts)


def _tidy(text: str) -> str:
    """"9-5" as "9 AM to 5 PM", once the box is left."""
    shifts, _ = read_day(text)
    return services.format_shifts(shifts) or text


# ─── Pay periods ─────────────────────────────────────────────────────────────

class PayPeriods(Records):
    title_text = "pay periods"
    hint = "a number, or a date like 12/3"

    def _missing(self) -> int:
        return len(self.app.db.missing_pay_periods(starter(SocksDatabase.list_pay_periods)))

    def find(self, text: str) -> list[Choice]:
        pay_table = self.app.pay_table()
        found = period_lines(pay_table, text)
        above, below = [Choice("add", "+ add pay period")], []
        if missing := self._missing():
            above.append(Choice("restore", f"restore {count(missing, 'missing pay period')}"))
        if pay_table.get_pay_dict():
            below.append(Choice("year", "delete a year"))
        if text:
            return found + [tool for tool in above + below if fits(text, tool.label)]
        return above + found + below

    def on_mount(self) -> None:
        current = services.current_pay_period(self.app.pay_table())
        self.call_after_refresh(self.query_one(Picker).light, str(current))

    def open(self, id: str) -> None:
        db = self.app.db
        if id == "year":
            self.app.push_screen(PickYear(_period_years(db)), self._delete_year)
        elif id == "restore":
            restored = db.restore_pay_periods(starter(SocksDatabase.list_pay_periods))
            self.reload(f"Restored {count(len(restored), 'pay period')}.")
        else:
            self.app.push_screen(PeriodForm(None if id == "add" else id), self.reload)

    def _delete_year(self, year: str | None) -> None:
        if year:
            number = self.app.db.count_pay_periods_in_year(year)
            self.sure(
                f"Delete {count(number, 'pay period')} from {year}?",
                lambda: f"Deleted {count(self.app.db.delete_pay_periods_in_year(year), 'pay period')} from {year}.")


def _period_years(db) -> list[str]:
    years = {date[-4:] for period in db.list_pay_periods() for date in (period.start_date, period.end_date)}
    return [year for year in sorted(years) if db.count_pay_periods_in_year(year)]


class PeriodForm(Form):
    # How a problem starts, and the field it is about.
    _ABOUT = {"Pay period": "period", "Start date": "start", "Due date": "due", "Payday": "pay"}

    def __init__(self, number: str | None):
        super().__init__()
        self._number = number

    @property
    def can_delete(self) -> bool:
        return self._number is not None

    @property
    def title_text(self) -> str:
        return f"pay period {self._number}" if self._number else "add pay period"

    def fields(self) -> ComposeResult:
        periods = self.app.db.list_pay_periods()
        if self._number:
            period = next(each for each in periods if each.pay_period == self._number)
            start, due, pay = period.start_date, period.due_date, period.pay_date
        else:
            following = calendar_view.next_period_defaults(periods, FIRST_PAY_PERIOD, LAST_PAY_PERIOD)
            start, due, pay = (
                services.date_from_input(following[key]) if following[key] else "" for key in ("start", "due", "pay"))
            yield Field("period", "Number", following["period"])
        yield Field("start", "Start", start, _ends)
        yield Field("due", "Due", due, _weekday)
        yield Field("pay", "Payday", pay, _weekday)

    def action_save(self) -> None:
        values, db = self.values(), self.app.db
        try:
            number = self._number or parse_pay_period(values["period"])
            dates = [
                services.date_from_input(values[key], label)
                for key, label in (("start", "Start date"), ("due", "Due date"), ("pay", "Payday"))
            ]
            if self._number:
                db.update_pay_period(number, *dates)
            else:
                db.create_pay_period(number, *dates)
        except DatabaseError as exc:
            field = next((key for text, key in self._ABOUT.items() if str(exc).startswith(text)), "start")
            self.show_wrong({field if field in values else "start": str(exc)})
            return
        self.dismiss("Saved." if self._number else f"Pay period {number} added.")

    def action_delete(self) -> None:
        def answered(yes: bool | None) -> None:
            if yes:
                self.app.db.delete_pay_period(self._number)
                self.dismiss(f"Pay period {self._number} deleted.")

        self.app.push_screen(Confirm(f"Delete pay period {self._number}?"), answered)


def _weekday(text: str) -> str:
    date = calendar_view.to_date(text)
    return f"{date:%A}" if date else ""


def _ends(text: str) -> str:
    date = calendar_view.to_date(text)
    if not date:
        return ""
    end = date + dt.timedelta(days=DAYS_PER_PAY_PERIOD - 1)
    return f"{date:%A}, to {calendar_view.short_date(end, date.year)}"


class PickYear(Records):
    title_text = "which year?"

    def __init__(self, years: list[str]):
        super().__init__()
        self._years = years

    def find(self, text: str) -> list[Choice]:
        return [Choice(year, year) for year in self._years if fits(text, year)]

    def open(self, id: str) -> None:
        self.dismiss(id)


# ─── Days off ────────────────────────────────────────────────────────────────

class DaysOff(Records):
    title_text = "days off"
    hint = "a date like 12/25 to add one"

    def find(self, text: str) -> list[Choice]:
        db, today = self.app.db, dt.date.today()
        saved = sorted(filter(None, map(calendar_view.to_date, db.list_invalid_dates())))
        # What is coming up first, then what has passed, latest first.
        saved = [date for date in saved if date >= today] + [date for date in reversed(saved) if date < today]
        typed = _typed_dates(text, today)
        if typed:
            return [_day_choice(date) for date in typed if date in saved] + [
                Choice(f"add {date:%m/%d/%Y}", f"+ {_long(date)}") for date in typed if date not in saved]
        found = [_day_choice(date) for date in saved if fits(text, _long(date), f"{date.month}/{date.day}/{date.year}")]
        tools = []
        if missing := len(db.missing_invalid_dates(starter(SocksDatabase.list_invalid_dates))):
            tools.append(Choice("restore", f"restore {count(missing, 'missing day')} off"))
        if saved:
            tools.append(Choice("year", "delete a year"))
        return found + [tool for tool in tools if fits(text, tool.label)]

    def open(self, id: str) -> None:
        db = self.app.db
        what, _, date = id.partition(" ")
        if what == "year":
            years = sorted({each[-4:] for each in db.list_invalid_dates()})
            self.app.push_screen(PickYear(years), self._delete_year)
        elif what == "restore":
            restored = db.restore_invalid_dates(starter(SocksDatabase.list_invalid_dates))
            self.reload(f"Restored {count(len(restored), 'day')} off.")
        elif what == "add":
            db.create_invalid_date(date)
            self.reload(f"{calendar_view.day_date(date)} is a day off.")
        else:
            def delete() -> str:
                db.delete_invalid_date(date)
                return f"{calendar_view.day_date(date)} is not a day off anymore."

            self.sure(f"Take {calendar_view.day_date(date)} off the list?", delete, "")

    def _delete_year(self, year: str | None) -> None:
        if year:
            number = self.app.db.count_invalid_dates_in_year(year)
            self.sure(
                f"Delete {count(number, 'day')} off from {year}?",
                lambda: f"Deleted {count(self.app.db.delete_invalid_dates_in_year(year), 'day')} off from {year}.")


def _long(date: dt.date) -> str:
    return f"{date:%a}, {calendar_view.short_date(date, 0)}"


def _day_choice(date: dt.date) -> Choice:
    return Choice(f"is {date:%m/%d/%Y}", _long(date))


def _typed_dates(text: str, today: dt.date) -> list[dt.date]:
    """The dates "12/25" can mean: this year's and next year's, unless a year is typed."""
    typed = re.fullmatch(r"([0-9]{1,2})/([0-9]{1,2})(?:/([0-9]{4}))?", text)
    if not typed:
        return []
    month, day, year = typed.groups()
    dates = []
    for each in [int(year)] if year else [today.year, today.year + 1]:
        try:
            dates.append(dt.date(each, int(month), int(day)))
        except ValueError:
            pass
    return sorted(dates, key=lambda date: (date < today, date))  # the coming one first


# ─── Saved timesheets ────────────────────────────────────────────────────────

class Timesheets(Records):
    title_text = "timesheets"
    hint = "a name, number or month"
    BINDINGS = [
        Binding("ctrl+d", "delete", "delete", key_display="ctrl+d", priority=True),
        Binding("ctrl+f", "folder", "folder", key_display="ctrl+f", priority=True),
    ]

    def find(self, text: str) -> list[Choice]:
        sheets = services.describe_timesheets(
            places.timesheets(), self.app.db.list_employees(), self.app.pay_table(), dt.date.today())
        return [
            Choice(sheet["file"], sheet["owner"] or sheet["file"],
                   f"{sheet['number']}, {sheet['range']}" if sheet["number"] else "")
            for sheet in sheets if fits(text, sheet["owner"], sheet["file"], str(sheet["number"]), sheet["range"])
        ]

    def open(self, id: str) -> None:
        self.app.open_path(places.timesheets() / id)

    def action_folder(self) -> None:
        places.timesheets().mkdir(parents=True, exist_ok=True)
        self.app.open_path(places.timesheets())

    def action_delete(self) -> None:
        lit = self.query_one(Picker).lit
        if lit is None:
            return

        def delete() -> str:
            try:
                (places.timesheets() / lit.id).unlink(missing_ok=True)
            except OSError:
                self.complain(f"Couldn't delete {lit.id}. If it's open in another program, close it and try again.")
                return ""
            return "Timesheet deleted."

        self.sure(f"Delete {lit.id}?", delete)
