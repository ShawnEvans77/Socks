"""The terminal app: the home screen, settings, and the app that holds them."""

from __future__ import annotations

import datetime as dt
import os
import threading
import time
import traceback
from pathlib import Path

from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Input, OptionList, Static

from src import services
from src.objects.pay_table import PayTable
from src.utils import places, updates
from src.utils.database import SocksDatabase

from . import look
from .parts import Choice, Page, Picker
from .records import DaysOff, EmployeeForm, Employees, PayPeriods, Timesheets, fits
from .sock import SockView
from .timesheet import Timesheet

_COMMANDS = (
    ("/employees", ""),
    ("/periods", "pay periods"),
    ("/days-off", ""),
    ("/timesheets", "open or delete a PDF"),
    ("/settings", "how the PDF prints the pay period"),
    ("/update", ""),
    ("/quit", ""),
)


class Home(Page):
    """Type a name for a timesheet, or / for everything else."""

    BINDINGS = [Binding("escape", "back", "clear", show=False)]

    def body(self) -> ComposeResult:
        with Horizontal(id="head"):
            yield SockView("socks")
            with Vertical(id="words"):
                yield Static("socks", classes="title")
                yield Static(id="period")
                yield Static(id="due", classes="soft")
                yield Static(id="update", classes="gold")
        yield Picker(self._find, "a name, or / for more")

    def on_mount(self) -> None:
        self._show_update()
        if updates.asks():
            self.set_interval(0.5, self._show_update)

    def on_screen_resume(self) -> None:
        # Anything may have changed behind another screen, or overnight.
        today, pay_table = dt.date.today(), self.app.pay_table()
        number = services.current_pay_period(pay_table, today)
        period = services.period_view(pay_table, number, today) if number else None
        self.query_one("#period", Static).update(f"pay period {number}, {period['range']}" if period else "")
        last = services.still_due(pay_table, today)
        self.query_one("#due", Static).update(f"{last['number']} is due {last['due']}" if last else "")
        self.query_one(Picker).reload()

    def _show_update(self) -> None:
        release = updates.known()
        self.query_one("#update", Static).update(f"{release.version} is out, /update" if release else "")

    def _find(self, text: str) -> list[Choice]:
        if text.startswith("/"):
            typed = text[1:].casefold()
            return [Choice(name, name, about) for name, about in _COMMANDS if typed in name]
        people = [
            Choice(f"is {person.name}", person.name)
            for person in self.app.db.list_employees() if fits(text, person.name)
        ]
        if people:
            return people
        return [Choice(f"add {text}", f"+ add {text or 'employee'}")]

    @on(Picker.Lit)
    def _lit(self, event: Picker.Lit) -> None:
        id = event.choice.id if event.choice else ""
        self.query_one(SockView).show(id.removeprefix("is ") if id.startswith("is ") else "socks")

    @on(Picker.Picked)
    def _picked(self, event: Picker.Picked) -> None:
        id = event.choice.id
        self.query_one(Picker).clear()
        if id.startswith("is "):
            self.app.push_screen(Timesheet(id.removeprefix("is ")))
        elif id.startswith("add "):
            typed = id.removeprefix("add ")
            self.app.push_screen(
                EmployeeForm(typed=typed.title() if typed.islower() else typed),
                lambda message: message and self.say(message))
        elif id == "/quit":
            self.app.exit()
        else:
            pages = {
                "/employees": Employees, "/periods": PayPeriods, "/days-off": DaysOff,
                "/timesheets": Timesheets, "/settings": Settings, "/update": Update,
            }
            self.app.push_screen(pages[id]())

    def action_back(self) -> None:
        self.query_one(Picker).clear()


class Settings(Page):
    def body(self) -> ComposeResult:
        yield Static("pay period on the PDF", classes="title")
        yield OptionList()

    def on_mount(self) -> None:
        self._show()

    def _show(self) -> None:
        pay_table = self.app.pay_table()
        samples = services.period_samples(pay_table)
        options = self.query_one(OptionList)
        options.clear_options()
        for sample, chosen in ((samples["dates"], pay_table.prints_dates), (samples["number"], not pay_table.prints_dates)):
            options.add_option(f"{'●' if chosen else '○'} {sample}")
        options.highlighted = 0 if pay_table.prints_dates else 1

    @on(OptionList.OptionSelected)
    def _chose(self, event: OptionList.OptionSelected) -> None:
        self.app.db.set_prints_period_dates(event.option_index == 0)
        self._show()
        self.say("Saved.")


class Update(Page):
    """This version, and the new one when there is one."""

    BINDINGS = [Binding("enter", "install", "update", key_display="enter")]

    def __init__(self) -> None:
        super().__init__()
        self._release: updates.Release | None = None
        self._busy = False

    def body(self) -> ComposeResult:
        yield Static(f"socks {updates.current()}", classes="title")
        yield Static("Checking for a new version...", id="news", markup=False)

    def on_mount(self) -> None:
        self._check()

    def check_action(self, action: str, parameters) -> bool:
        return action != "install" or (self._release is not None and not self._busy)

    def _tell(self, text: str) -> None:
        self.query_one("#news", Static).update(text)

    @work(thread=True)
    def _check(self) -> None:
        latest = updates.check_now()
        self.app.call_from_thread(self._checked, latest)

    def _checked(self, latest: updates.Release | None) -> None:
        if latest is None:
            self._tell("Couldn't reach GitHub. Check the internet connection and try again.")
        elif updates.offers(latest):
            self._release = latest
            self._tell("\n".join([f"{latest.version} is out.", "", *(f"· {note}" for note in latest.notes)]))
        else:
            self._tell("This is the newest version.")
        self.refresh_bindings()

    def action_install(self) -> None:
        self._busy = True
        self.refresh_bindings()
        self._tell(f"Downloading {self._release.version}...")
        self._install()

    @work(thread=True)
    def _install(self) -> None:
        try:
            updates.start_installer(updates.download(self._release), reopen="cmd")
        except updates.UpdateError as exc:
            self.app.call_from_thread(self._failed, str(exc))
        else:
            self.app.call_from_thread(self.app.exit)  # the installer opens Socks again

    def _failed(self, problem: str) -> None:
        self._busy = False
        self.refresh_bindings()
        self._tell(problem)


class SocksApp(App):
    TITLE = "Socks"
    CSS = look.CSS
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = [
        Binding("ctrl+c", "leave", show=False, priority=True),
        Binding("ctrl+q", "quit", show=False, priority=True),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.register_theme(look.THEME)
        self.theme = "socks"
        self._leaving = 0.0
        self.problem = ""

    @property
    def db(self) -> SocksDatabase:
        return SocksDatabase()

    def pay_table(self) -> PayTable:
        return PayTable(self.db, ensure_schema=False)

    def on_mount(self) -> None:
        self.db.ensure_schema()
        updates.check_soon()
        self.push_screen(Home())

    def on_ready(self) -> None:
        threading.Thread(target=_warm_up, daemon=True).start()

    def go_home(self) -> None:
        while not isinstance(self.screen, Home):
            self.pop_screen()

    def open_path(self, path: Path) -> None:
        """Open a PDF or folder with the computer's own program for it."""
        try:
            os.startfile(path)
        except AttributeError:
            self.notify(str(path), markup=False)
        except OSError:
            self.notify(f"Couldn't open {path.name}.", severity="error", markup=False)

    def action_leave(self) -> None:
        """Copy what is selected. Otherwise quit, on the second press."""
        if isinstance(self.focused, Input) and self.focused.selected_text:
            self.focused.action_copy()
        elif text := self.screen.get_selected_text():
            self.copy_to_clipboard(text)
            self.screen.clear_selection()
        elif time.monotonic() - self._leaving < 2:
            self.exit()
        else:
            self._leaving = time.monotonic()
            self.notify("Press Ctrl+C again to quit.", timeout=2)

    def _handle_exception(self, error: Exception) -> None:
        self.problem = "".join(traceback.format_exception(error))
        super()._handle_exception(error)


def _warm_up() -> None:
    """Load the PDF tools while the questions are being answered."""
    from src.objects.sheet_writer import warm_up

    warm_up(str(places.template_pdf()))
