"""The whole terminal app behind one start menu. This is what SocksCmd.exe runs.

    py -m app.menu
"""

import os
import sys
import traceback
import webbrowser

from app import console
from app import main as timesheet
from crud import crud
from src import services
from src.constants import guide
from src.constants.version import VERSION
from src.utils import places, updates
from src.utils.database import SocksDatabase
from src.utils.terminal import Color, color, prepare


def _make_timesheet() -> bool:
    # Read the database again, so one timesheet's missed days never reach the next
    # and anything changed since is picked up.
    guide.Tables.pay_table.forget()
    guide.Tables.schedule_table.forget()
    if not guide.Tables.schedule_table.value.db.list_employees():
        console.blank()
        console.warn("There are no employees yet. Choose 2, then 3 (New Employee), to add yourself.")
        return False
    return timesheet.main(in_menu=True)


def _open_timesheets() -> bool:
    folder = places.timesheets()
    folder.mkdir(parents=True, exist_ok=True)
    console.blank()
    console.info(f"Your timesheets are in {folder}")
    if hasattr(os, "startfile"):
        os.startfile(folder)
    return False


def _period_on_pdf() -> bool:
    guide.Tables.pay_table.forget()
    pay_table = guide.Tables.pay_table.value
    samples = services.period_samples(pay_table)
    console.blank()
    print(f"  {color('Pay period on the PDF', Color.BOLD)}")
    for key, sample, chosen in (
        ("1", samples["dates"], pay_table.prints_dates),
        ("2", samples["number"], not pay_table.prints_dates),
    ):
        now = f"  {color('(now)', Color.YELLOW)}" if chosen else ""
        print(f"  {color(key, Color.CYAN, Color.BOLD)}  {sample}{now}")
    console.blank()
    while True:
        try:
            choice = console.prompt("Type 1 or 2", hint="b to go back")
        except console.BackApp:
            return False
        except console.QuitApp:
            return True
        if choice in ("1", "2"):
            break
        console.warn("Type 1 or 2.")
    pay_table.db.set_prints_period_dates(choice == "1")
    console.success("Saved.")
    return False


def _update() -> bool:
    """Download the newest Socks and let its installer take over. True closes this window."""
    release = updates.known()
    if release is None:
        return False
    console.blank()
    if not places.INSTALLED:
        console.info(f"Get Socks {release.version} here: {release.page}")
        webbrowser.open(release.page)
        return False
    console.info(f"Downloading Socks {release.version}...")
    try:
        updates.start_installer(updates.download(release), reopen="cmd")
    except updates.UpdateError as exc:
        console.error(str(exc))
        return False
    console.info("Installing. Socks opens again when it is done.")
    return True


_CHOICES = {
    "1": ("Make a timesheet", _make_timesheet),
    "2": ("Employees, pay periods and days off", crud.main),
    "3": ("Open my timesheets folder", _open_timesheets),
    "4": ("Pay period on the PDF", _period_on_pdf),
}


def _show() -> None:
    console.blank()
    console.rule("═")
    print(f"  {color('SOCKS', Color.CYAN, Color.BOLD)}  {color(VERSION, Color.DIM)}")
    console.rule("═")
    for key, (label, _) in _CHOICES.items():
        print(f"  {color(key, Color.CYAN, Color.BOLD)}  {label}")
    if release := updates.known():
        print(f"  {color('u', Color.YELLOW, Color.BOLD)}  Update to {release.version}")
    print(f"  {color('q', Color.CYAN, Color.BOLD)}  Quit")
    console.blank()


def main() -> None:
    SocksDatabase().ensure_schema()
    timesheet.get_ready()
    # Offline, this finds nothing and the menu never mentions it. The first
    # menu waits a second for the answer, so a new version shows straight away.
    updates.check_soon()
    updates.wait(1)
    while True:
        _show()
        choice = input(color("  ▶ Type a number and press Enter: ", Color.CYAN)).strip().casefold()
        if choice in ("q", "exit()"):
            return
        if choice == "u" and updates.known():
            if _update():
                return
            continue
        if choice not in _CHOICES:
            console.blank()
            console.warn("Type 1, 2, 3, 4 or q.")
            continue
        _, run = _CHOICES[choice]
        if run():  # exit() was typed
            return


def start() -> None:
    prepare("Socks")
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        pass
    except Exception:
        # The window closes with the program, so keep it open to be read.
        traceback.print_exc()
        console.blank()
        console.error("Socks ran into a problem and has to close.")
        try:
            input("  Press Enter to close this window. ")
        except (KeyboardInterrupt, EOFError):
            pass
        sys.exit(1)


if __name__ == "__main__":
    start()
