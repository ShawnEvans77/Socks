"""Making a timesheet: did anything change, which days, and the finished PDF."""

from __future__ import annotations

import datetime as dt

from textual import events, on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Grid, Horizontal, Vertical
from textual.message import Message
from textual.widgets import Button, Input, OptionList, Static

from src import calendar_view, services
from src.utils import places, times
from src.utils.database import DatabaseError, ValidationError, day_hours, normalize_shift_segments

from .parts import Choice, Choices, Page, Picker
from .sock import SockView

_WEEK = 7


def hours_text(hours: float) -> str:
    return f"{hours:g} {'hour' if hours == 1 else 'hours'}"


def read_day(text: str) -> tuple[tuple[tuple[str, str], ...], str]:
    """The shifts typed on one line, and what is wrong with them."""
    try:
        return normalize_shift_segments(times.read_shifts(text)), ""
    except (ValueError, ValidationError) as exc:
        return (), str(exc)


def say_day(text: str) -> str:
    """What a typed day means: "9 AM to 5 PM, 8 hours"."""
    shifts, problem = read_day(text)
    if problem or not shifts:
        return problem
    return f"{services.format_shifts(shifts)}, {hours_text(day_hours(shifts))}"


def period_lines(pay_table, text: str) -> list[Choice]:
    """The pay periods that fit what is typed. A whole number comes before longer ones."""
    choices = services.period_choices(pay_table, dt.date.today())
    found = sorted(services.matching_periods(text, choices), key=lambda each: str(each["number"]) != text)
    return [
        Choice(str(each["number"]), str(each["number"]), each["range"] + ("  now" if each["now"] else ""), each["now"])
        for each in found
    ]


class PickPeriod(Page):
    """Any pay period, by number, date or month."""

    def body(self) -> ComposeResult:
        yield Static("which pay period?", classes="title")
        yield Picker(self._find, "its number, or a date in it like 12/3")

    def _find(self, text: str) -> list[Choice]:
        return period_lines(self.app.pay_table(), text)

    def on_mount(self) -> None:
        current = services.current_pay_period(self.app.pay_table())
        self.call_after_refresh(self.query_one(Picker).light, str(current))

    @on(Picker.Picked)
    def _picked(self, event: Picker.Picked) -> None:
        self.dismiss(int(event.choice.id))


class AskEmplid(Page):
    def __init__(self, name: str):
        super().__init__()
        self._name = name

    def body(self) -> ComposeResult:
        yield Static("what's your EMPLID?", classes="title")
        yield Input(classes="box")

    @on(Input.Submitted)
    def _entered(self, event: Input.Submitted) -> None:
        try:
            self.app.db.set_employee_emplid(self._name, event.value)
        except DatabaseError as exc:
            self.complain(str(exc))
        else:
            self.dismiss(True)


class Timesheet(Page):
    """One person and one pay period. Asks whether anything changed."""

    AUTO_FOCUS = ""
    BINDINGS = [
        Binding("n", "answer('no')", "no"),
        Binding("y", "answer('yes')", "yes"),
        Binding("p", "period", "pay period"),
        Binding("left,up", "app.focus_previous", show=False),
        Binding("right,down", "app.focus_next", show=False),
    ]

    def __init__(self, name: str):
        super().__init__()
        self.person = name
        self.number: int | None = None
        self.answers: dict[int, dict] = {}
        self._busy = False

    def body(self) -> ComposeResult:
        with Horizontal(id="head"):
            yield SockView(self.person)
            with Vertical(id="words"):
                yield Static(self.person, classes="title", markup=False)
                yield Static(id="period")
                yield Static(id="dates", classes="soft")
                yield Static(id="closed", classes="soft")
        yield Static("did anything change?", classes="title")
        yield Choices()

    def on_mount(self) -> None:
        self._use(services.current_pay_period(self.app.pay_table()))
        if self.number is None:
            self._pick_period()
        else:
            self._need_emplid()

    # ── Who and when ──

    def _need_emplid(self) -> None:
        if services.find_employee(self.app.db.list_employees(), self.person).emplid:
            return

        def asked(saved: bool | None) -> None:
            if not saved:
                self.leave()

        self.app.push_screen(AskEmplid(self.person), asked)

    def _pick_period(self) -> None:
        if not self.app.pay_table().get_pay_dict():
            self.complain("There are no pay periods yet. Add one with /periods.")
            self.call_after_refresh(self.leave)
            return

        def picked(number: int | None) -> None:
            if number is None and self.number is None:
                self.dismiss(None)
                return
            if number is not None and number != self.number:
                self.answers = {}
                self._use(number)
            self._need_emplid()

        self.app.push_screen(PickPeriod(), picked)

    def _use(self, number: int | None) -> None:
        self.number = number
        if number is None:
            return
        pay_table = self.app.pay_table()
        period = services.period_view(pay_table, number, dt.date.today())
        closed = [day.name for day in self.days() if day.is_holiday and day.scheduled]
        self.query_one("#period", Static).update(f"pay period {number}")
        self.query_one("#dates", Static).update(period["range"])
        self.query_one("#closed", Static).update(f"closed {services.join_days(closed)}" if closed else "")

    def days(self) -> list[services.Day]:
        employee = services.find_employee(self.app.db.list_employees(), self.person)
        return services.build_days(self.app.pay_table(), employee.schedule, self.number)

    def action_period(self) -> None:
        self._pick_period()

    # ── The answer ──

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.action_answer(event.button.id)

    def action_answer(self, answer: str) -> None:
        if self._busy:
            return
        if answer == "yes":
            self.app.push_screen(PickDays(self))
        else:
            self.make([])

    def make(self, answers: list[dict]) -> None:
        """Make the PDF. The calendar also calls this, with what changed."""
        if self._busy:
            return
        self._busy = True
        self._make(answers)

    @work(thread=True)
    def _make(self, answers: list[dict]) -> None:
        try:
            db, pay_table = self.app.db, self.app.pay_table()
            employee = services.find_employee(db.list_employees(), self.person)
            days = services.build_days(pay_table, employee.schedule, self.number)
            changes = services.apply_answers(days, answers)
            if wrong := [f"{day.name}: {day.error}" for day in days if day.error]:
                raise ValidationError(" ".join(wrong))
            made = services.make_timesheet(
                db, pay_table, employee, self.number, days, changes,
                places.template_pdf(), places.timesheets(),
            )
        except services.SaveError as exc:
            self.app.call_from_thread(self._made, None, str(exc))
        except (DatabaseError, ValueError, OSError) as exc:
            self.app.call_from_thread(self._made, None, f"Couldn't make the timesheet. {exc}")
        else:
            self.app.call_from_thread(self._made, made, "")

    def _made(self, made: services.Made | None, problem: str) -> None:
        self._busy = False
        if made is None:
            self.complain(problem)
            return
        period = services.period_view(self.app.pay_table(), self.number, dt.date.today())
        payday = calendar_view.day_date(self.app.pay_table().pay_date_string(self.number))
        self.app.push_screen(Result(self.person, period, payday, made))


# ─── Which days were different ───────────────────────────────────────────────

class DayTile(Static):
    def __init__(self, index: int):
        super().__init__(id=f"day-{index}")
        self.index = index


class Calendar(Vertical, can_focus=True):
    """The fourteen days. Arrows move, and clicking a day picks it."""

    BINDINGS = [
        Binding("left", "move(-1)", show=False),
        Binding("right", "move(1)", show=False),
        Binding("up", f"move(-{_WEEK})", show=False),
        Binding("down", f"move({_WEEK})", show=False),
        Binding("enter,space", "pick", "change", key_display="enter"),
        Binding("m", "missed", "missed"),
        Binding("backspace,delete", "undo", "undo", key_display="backspace"),
    ]

    class Moved(Message):
        pass

    class Did(Message):
        """Something to do with the day that is lit."""

        def __init__(self, what: str, typed: str = ""):
            super().__init__()
            self.what, self.typed = what, typed

    def __init__(self) -> None:
        super().__init__()
        self.here = 0

    def compose(self) -> ComposeResult:
        with Grid(id="weeks"):
            for week in range(2):
                for weekday in range(_WEEK):
                    yield DayTile(week * _WEEK + weekday)
                yield Static(id=f"week-{week}", classes="week")

    def go(self, index: int) -> None:
        self.query_one(f"#day-{self.here}").remove_class("here")
        self.here = index
        self.query_one(f"#day-{index}").add_class("here")
        self.post_message(self.Moved())

    def action_move(self, by: int) -> None:
        if 0 <= self.here + by < 2 * _WEEK:
            self.go(self.here + by)

    def action_pick(self) -> None:
        self.post_message(self.Did("pick"))

    def action_missed(self) -> None:
        self.post_message(self.Did("missed"))

    def action_undo(self) -> None:
        self.post_message(self.Did("undo"))

    def on_key(self, event: events.Key) -> None:
        # Typing a time starts on this day's hours straight away.
        if event.character and event.character in "0123456789":
            event.stop()
            self.post_message(self.Did("hours", event.character))

    def on_click(self, event: events.Click) -> None:
        if isinstance(event.widget, DayTile):
            self.go(event.widget.index)
            self.action_pick()


class PickDays(Page):
    """Which days were different? Only a day someone changes is ever sent."""

    BINDINGS = [Binding("ctrl+s", "make", "make my timesheet", key_display="ctrl+s", priority=True)]

    def __init__(self, sheet: Timesheet):
        super().__init__()
        self.sheet = sheet
        self.days: list[services.Day] = []

    def body(self) -> ComposeResult:
        yield Static("which days were different?", classes="title")
        yield Calendar()
        yield Static(id="total")
        yield Static(id="day", markup=False)
        yield OptionList(id="what")
        yield Input(id="hours", placeholder="9 to 5, or 9 to 12, 1 to 5", select_on_focus=True)
        yield Static(id="read", classes="soft", markup=False)

    @property
    def answers(self) -> dict[int, dict]:
        return self.sheet.answers

    @property
    def day(self) -> services.Day:
        return self.days[self.query_one(Calendar).here]

    def on_mount(self) -> None:
        self.days = self.sheet.days()
        today = dt.date.today()
        here = next((day.index for day in self.days if day.date.date() == today), 0)
        self.query_one(Calendar).go(here)
        self.show()

    def show(self) -> None:
        """Draw every day the way the PDF will count it."""
        days = [services.Day(day.index, day.date, day.scheduled, day.is_holiday) for day in self.days]
        try:
            changes = services.apply_answers(days, list(self.answers.values()))
            summary = services.summarize(days, changes)
            shifts = [services.worked_shifts(day, changes) for day in days]
        except ValidationError as exc:  # a saved schedule from long ago that makes no sense
            self.complain(f"{exc} Fix it in /employees.")
            self.call_after_refresh(self.leave)
            return
        for day, worked in zip(days, shifts):
            answer = self.answers.get(day.index)
            if answer and answer["kind"] == "missed":
                look, below = "missed", "missed"
            elif worked:
                look, below = "changed" if answer else "worked", f"{day_hours(worked):g}"
            else:
                look, below = "", "closed" if day.is_holiday else "·"
            tile = self.query_one(f"#day-{day.index}", DayTile)
            tile.set_classes(look + (" here" if day.index == self.query_one(Calendar).here else ""))
            tile.update(f"{day.date:%a} {day.date.day}\n{below}".lower())
        for week, hours in enumerate(summary.week_totals):
            self.query_one(f"#week-{week}", Static).update(f"\n{hours:g}")
        self.query_one("#total", Static).update(hours_text(summary.total))
        here = shifts[self.day.index]
        self.query_one("#day", Static).update(
            self.day.name + (f"   {services.format_shifts(here)}" if here else ""))

    @on(Calendar.Moved)
    def _moved(self) -> None:
        self._close()
        self.show()

    @on(Calendar.Did)
    def _did(self, event: Calendar.Did) -> None:
        day = self.day
        if event.what == "undo":
            self.answers.pop(day.index, None)
            self.show()
        elif event.what == "hours":
            self._ask_hours(event.typed)
        elif event.what == "missed":
            if day.works_by_default:
                self._answer("missed")
        elif day.works_by_default:
            self._ask_what()
        else:
            self._ask_hours()

    def _answer(self, kind: str, **more) -> None:
        index = self.day.index
        self.answers[index] = {"day": index, "kind": kind, **more}
        self._close()
        self.show()

    # ── What happened on a day ──

    def _ask_what(self) -> None:
        self._close()
        what = self.query_one("#what", OptionList)
        what.clear_options()
        what.add_option("missed it")
        if len(self.day.scheduled) > 1:
            what.add_options([f"missed {services.format_shifts([shift])}" for shift in self.day.scheduled])
        what.add_option("different hours")
        what.highlighted = None  # nothing about pay is ever picked for anyone
        what.display = True
        what.focus()

    @on(OptionList.OptionSelected, "#what")
    def _said(self, event: OptionList.OptionSelected) -> None:
        at, last = event.option_index, event.option_list.option_count - 1
        if at == 0:
            self._answer("missed")
        elif at == last:
            self._ask_hours()
        else:
            self._answer("part", skipped=[at - 1])

    def _ask_hours(self, typed: str = "") -> None:
        self._close()
        answer = self.answers.get(self.day.index)
        if not typed and answer and answer["kind"] == "custom":
            shifts = services.parse_intervals(*answer["times"])
        else:
            shifts = self.day.scheduled if self.day.works_by_default else ()
        box = self.query_one("#hours", Input)
        box.select_on_focus = not typed
        box.value = typed or services.format_shifts(shifts)
        box.display = True
        box.focus()
        box.cursor_position = len(box.value)

    @on(Input.Changed, "#hours")
    def _typing(self, event: Input.Changed) -> None:
        if event.input.display:
            self.query_one("#read", Static).set_class(False, "wrong")
            shifts, _ = read_day(event.value)
            self.query_one("#read", Static).update(say_day(event.value) if shifts else "")

    @on(Input.Submitted, "#hours")
    def _typed(self, event: Input.Submitted) -> None:
        shifts, problem = read_day(event.value)
        if problem or not shifts:
            read = self.query_one("#read", Static)
            read.update(problem or "Enter the hours you worked on this day.")
            read.set_class(True, "wrong")
            return
        self._answer("custom", times=services.shift_fields(shifts))

    def _close(self) -> None:
        for each in ("#what", "#hours"):
            self.query_one(each).display = False
        self.query_one("#read", Static).update("")
        self.query_one(Calendar).focus()

    def action_back(self) -> None:
        if self.query_one("#what").display or self.query_one("#hours").display:
            self._close()
        else:
            self.dismiss(None)

    def action_make(self) -> None:
        # Hours still in the box count only once they are entered.
        if self.query_one("#hours").display:
            self.query_one("#read", Static).update("Press Enter to use these hours first.")
        else:
            self.sheet.make(list(self.answers.values()))


# ─── The finished timesheet ──────────────────────────────────────────────────

class Result(Page):
    AUTO_FOCUS = ""
    BINDINGS = [
        Binding("enter", "home", "done", key_display="enter"),
        Binding("o", "open", "open PDF"),
        Binding("f", "folder", "folder"),
        Binding("escape", "back", "change something"),
    ]

    def __init__(self, name: str, period: dict, payday: str, made: services.Made):
        super().__init__()
        self.person, self._period, self._payday, self.made = name, period, payday, made

    def body(self) -> ComposeResult:
        weeks = " and ".join(f"{hours:g}" for hours in self.made.summary.week_totals)
        with Horizontal(id="result"):
            yield SockView(self.person, knit=True)
            with Vertical(id="facts"):
                yield Static(self.person, markup=False)
                yield Static(hours_text(self.made.summary.total), id="big")
                yield Static(weeks, classes="soft")
                yield Static(f"\ndue     {self._period['due']}\npayday  {self._payday}", markup=False)
        yield Static(f"\n{self.made.path.name}", classes="soft", markup=False)

    def action_open(self) -> None:
        self.app.open_path(self.made.path)

    def action_folder(self) -> None:
        self.app.open_path(self.made.path.parent)

    def action_home(self) -> None:
        self.app.go_home()
