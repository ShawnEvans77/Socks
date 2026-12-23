"""The full screen terminal app, driven by its keys. It has to make the same timesheets
as the web app, and every record the web app can change can be changed here too."""

import asyncio
import datetime as dt
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfReader
from textual import events
from textual.widgets import Input, OptionList, Static

from app import records, timesheet, tui
from app.parts import Confirm, Picker
from app.sock import ROWS, WIDTH, picked, sock
from src import services
from src.utils import places, updates
from src.utils.database import SocksDatabase
from web.app import create_app

# 04/05/2026 is a Sunday, so Mondays are 04/06 and 04/13, Thursdays 04/09 and 04/16.
SCHEDULE = [
    [], [("9AM", "12PM")], [], [("1PM", "4PM")], [("12PM", "2PM"), ("2:15PM", "3:15PM")], [], [],
]
NADIA = "Nadia de la Cruz"


class TerminalAppTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        for change in (
            patch.dict(os.environ, {"SOCKS_HOME": str(self.home), "SOCKS_PRETEND_VERSION": ""}),
            patch.object(tui, "_warm_up"),
            # Nothing is copied from the pay periods and days off that come with Socks.
            patch.object(places, "starter_database", return_value=self.home / "starter.db"),
        ):
            change.start()
            self.addCleanup(change.stop)
        self.db = SocksDatabase()
        self.db.ensure_schema()
        self.db.create_employee(NADIA, SCHEDULE, "90000001", "20.50", "Math", "700-12", "0042")
        self.db.create_pay_period("4", "04/05/2026", "04/20/2026", "04/30/2026")
        self.db.create_pay_period("5", "04/19/2026", "05/04/2026", "05/14/2026")
        self.db.create_invalid_date("04/08/2026")

    async def asyncSetUp(self):
        # Tests turn on asyncio's debugging, which makes the interface many times slower.
        asyncio.get_running_loop().set_debug(False)

    async def use(self, pilot, *steps):
        """Press each key, or type each "=text"."""
        for step in steps:
            if not step.startswith("="):
                await pilot.press(step)
            else:
                text = step[1:]
                if not isinstance(pilot.app.focused, Input):  # the first digit opens a day's hours
                    await pilot.press(text[0])
                    text = text[1:]
                pilot.app.focused.post_message(events.Paste(text))
                await pilot.pause()
            await pilot.app.workers.wait_for_complete()
            await pilot.pause()

    def run_app(self):
        self.app = tui.SocksApp()
        return self.app.run_test(size=(80, 24))

    def people(self):
        return {person.name: person for person in self.db.list_employees()}

    def text(self, selector):
        return str(self.app.screen.query_one(selector, Static).render())

    def shown(self):
        return [choice.label for choice in self.app.screen.query_one(Picker).choices]

    # ── Timesheets ──

    def web_timesheet(self, **body):
        app = create_app(None, None, self.home / "web", starter_path=self.home / "none.db")
        response = app.test_client().post("/api/timesheet", json={"employee": NADIA, "period": "4", **body})
        self.assertEqual(response.status_code, 200, response.json)
        return response.json

    def assert_same_pdf(self, web):
        ours, theirs = (
            PdfReader(folder / web["file"]) for folder in (places.timesheets(), self.home / "web"))
        self.assertEqual(ours.metadata.title, theirs.metadata.title)
        self.assertEqual(ours.pages[0].extract_text(), theirs.pages[0].extract_text())

    async def start(self, pilot, *more):
        """Nadia's timesheet for pay period 4, which today isn't in."""
        await self.use(pilot, "=nad", "enter", "=4/10", "enter", *more)

    async def test_usual_hours_are_the_same_as_the_web_app(self):
        async with self.run_app() as pilot:
            await self.start(pilot)
            self.assertEqual(self.text("#period"), "pay period 4")
            self.assertEqual(self.text("#closed"), "closed Wed, Apr 8")
            await self.use(pilot, "n")
            self.assertIsInstance(self.app.screen, timesheet.Result)
            self.assertEqual(self.text("#big"), "15 hours")
            await self.use(pilot, "enter")
            self.assertIsInstance(self.app.screen, tui.Home)
        web = self.web_timesheet(changes="none")
        self.assertEqual((web["file"], web["total"]), ("Nadia_De_La_Cruz_Timesheet_4_2026.pdf", 15))
        self.assert_same_pdf(web)

    async def test_every_kind_of_change_is_the_same_as_the_web_app(self):
        async with self.run_app() as pilot:
            await self.start(pilot, "y")
            await self.use(
                pilot,
                "right", "m",                                                  # Monday 6, missed
                "right", "right", "right", "enter", "down", "down", "down", "enter",  # the second shift on the 9th
                "right", "=9-5", "enter",                                      # Friday, not scheduled
                "down", "left", "left", "left", "left", "enter", "up", "enter",  # Monday 13, different hours
                "ctrl+a", "ctrl+k", "=9-1230, 1:30-5", "enter",
            )
            total = self.text("#total")
            await self.use(pilot, "ctrl+s")
            self.assertIsInstance(self.app.screen, timesheet.Result)
        web = self.web_timesheet(changes="some", answers=[
            {"day": 1, "kind": "missed"},
            {"day": 4, "kind": "part", "skipped": [1]},
            {"day": 5, "kind": "custom", "times": ["9 AM", "5 PM", "", ""]},
            {"day": 8, "kind": "custom", "times": ["9 AM", "12:30 PM", "1:30 PM", "5 PM"]},
        ])
        self.assertEqual(total, f"{web['total']:g} hours")
        self.assert_same_pdf(web)

    async def test_nothing_about_pay_is_picked_for_anyone(self):
        async with self.run_app() as pilot:
            await self.start(pilot)
            self.assertIsNone(self.app.focused)
            await self.use(pilot, "enter")
            self.assertIsInstance(self.app.screen, timesheet.Timesheet)
            await self.use(pilot, "y", "right", "enter")
            self.assertIsNone(self.app.screen.query_one("#what", OptionList).highlighted)
            await self.use(pilot, "enter")
            self.assertEqual(self.app.screen.answers, {})
            self.assertFalse(places.timesheets().exists())

    async def test_undo_and_days_that_cannot_be_missed(self):
        async with self.run_app() as pilot:
            await self.start(pilot, "y")
            await self.use(pilot, "m")  # Sunday, off
            self.assertEqual(self.app.screen.answers, {})
            await self.use(pilot, "right", "m")
            self.assertEqual(self.text("#total"), "12 hours")
            await self.use(pilot, "backspace")
            self.assertEqual((self.app.screen.answers, self.text("#total")), ({}, "15 hours"))

    async def test_hours_that_make_no_sense_are_explained(self):
        async with self.run_app() as pilot:
            await self.start(pilot, "y")
            for typed, problem in (
                ("9", "Hours are written like"), ("5pm-9am", "before the start time"),
                ("9-12, 11-3", "before the first one ends"), ("9-10, 11-12, 1-2", "at most two shifts"),
            ):
                with self.subTest(typed=typed):
                    await self.use(pilot, f"={typed}", "enter")
                    self.assertIn(problem, self.text("#read"))
                    self.assertEqual(self.app.screen.answers, {})
                    await self.use(pilot, "escape")
            # Hours that were typed but not entered are never left out quietly.
            await self.use(pilot, "=9-5", "ctrl+s")
            self.assertIn("Press Enter", self.text("#read"))
            self.assertFalse(places.timesheets().exists())

    async def test_answers_stay_after_the_timesheet_but_not_for_the_next_one(self):
        async with self.run_app() as pilot:
            await self.start(pilot, "y")
            await self.use(pilot, "right", "m", "ctrl+s", "escape")
            self.assertEqual(self.text("#total"), "12 hours")
            await self.use(pilot, "escape", "escape")
            await self.start(pilot, "y")
            self.assertEqual(self.text("#total"), "15 hours")

    async def test_a_missing_emplid_is_asked_for_and_kept(self):
        self.db.create_employee("Theo Marchetti", SCHEDULE, None)
        async with self.run_app() as pilot:
            await self.use(pilot, "=theo", "enter", "=4", "enter")
            self.assertIsInstance(self.app.screen, timesheet.AskEmplid)
            await self.use(pilot, "=abc", "enter")
            self.assertIsInstance(self.app.screen, timesheet.AskEmplid)
            await self.use(pilot, "ctrl+a", "ctrl+k", "=90000001", "enter")  # Nadia's
            self.assertIsInstance(self.app.screen, timesheet.AskEmplid)
            await self.use(pilot, "ctrl+a", "ctrl+k", "=90000003", "enter")
            self.assertIsInstance(self.app.screen, timesheet.Timesheet)
            self.assertEqual(self.people()["Theo Marchetti"].emplid, "90000003")

    async def test_going_back_without_an_emplid_or_period_goes_home(self):
        self.db.create_employee("Theo Marchetti", SCHEDULE, None)
        async with self.run_app() as pilot:
            await self.use(pilot, "=theo", "enter", "=4", "enter", "escape")
            self.assertIsInstance(self.app.screen, tui.Home)
            await self.use(pilot, "=theo", "enter", "escape")
            self.assertIsInstance(self.app.screen, tui.Home)
            for number in "45":
                self.db.delete_pay_period(number)
            await self.use(pilot, "=theo", "enter")
            self.assertIsInstance(self.app.screen, tui.Home)

    async def test_the_current_pay_period_is_used(self):
        with patch.object(services, "current_pay_period", return_value=5):
            async with self.run_app() as pilot:
                await self.use(pilot, "=nad", "enter")
                self.assertEqual(self.text("#period"), "pay period 5")

    async def test_a_pdf_that_cannot_be_saved_is_explained(self):
        async with self.run_app() as pilot:
            await self.start(pilot)
            with patch.object(Path, "write_bytes", side_effect=PermissionError), \
                 patch.object(self.app, "notify") as notify:
                await self.use(pilot, "n")
            self.assertIn("open in another program", notify.call_args.args[0])
            self.assertIsInstance(self.app.screen, timesheet.Timesheet)

    # ── Employees ──

    async def test_the_first_person_is_added_from_home(self):
        self.db.delete_employee(NADIA)
        async with self.run_app() as pilot:
            await self.use(pilot, "=priya raman", "enter")
            self.assertIsInstance(self.app.screen, records.EmployeeForm)
            await self.use(pilot, "ctrl+s")
            self.assertEqual(self.people(), {})  # no EMPLID yet
            await self.use(pilot, "=90000004", *["down"] * 6, "=9-12, 1-5", "ctrl+s")
            self.assertIsInstance(self.app.screen, tui.Home)
            self.assertEqual(self.shown(), ["Priya Raman"])
        priya = self.people()["Priya Raman"]
        self.assertEqual((priya.emplid, priya.pay_rate, priya.department), ("90000004", "19.12", "Learning Center"))
        self.assertEqual(priya.schedule[1], (("9AM", "12PM"), ("1PM", "5PM")))

    async def test_an_employee_can_be_changed(self):
        async with self.run_app() as pilot:
            await self.use(
                pilot, "=/emp", "enter", "enter", "down", "ctrl+a", "ctrl+k", "=Rossi",
                "down", "down", "ctrl+a", "ctrl+k", "=9,50", "ctrl+s")
            self.assertIn(NADIA, self.people())  # 9,50 isn't an amount, so nothing is saved
            await self.use(pilot, "ctrl+a", "ctrl+k", "=21", *["down"] * 5, "ctrl+a", "ctrl+k", "=9am-9am", "ctrl+s")
            self.assertIsInstance(self.app.screen, records.EmployeeForm)
            await self.use(pilot, "ctrl+a", "ctrl+k", "ctrl+s")
        nadia = self.people()["Nadia de la Rossi"]
        self.assertEqual((nadia.pay_rate, nadia.schedule[1]), ("21.00", ()))
        self.assertEqual(nadia.schedule[4], (("12PM", "2PM"), ("2:15PM", "3:15PM")))

    async def test_an_employee_can_be_deleted_after_a_yes(self):
        async with self.run_app() as pilot:
            await self.use(pilot, "=/emp", "enter", "enter", "ctrl+d", "enter", "n")
            self.assertIn(NADIA, self.people())
            await self.use(pilot, "ctrl+d", "y")
            self.assertEqual(self.people(), {})

    async def test_unsaved_changes_are_not_lost_without_asking(self):
        async with self.run_app() as pilot:
            await self.use(pilot, "=/emp", "enter", "enter", "=x", "escape")
            self.assertIsInstance(self.app.screen, Confirm)
            await self.use(pilot, "n")
            self.assertIsInstance(self.app.screen, records.EmployeeForm)
            await self.use(pilot, "escape", "y")
            self.assertIsInstance(self.app.screen, records.Employees)
            await self.use(pilot, "enter", "escape")  # nothing typed, nothing to ask
            self.assertIsInstance(self.app.screen, records.Employees)
        self.assertIn(NADIA, self.people())

    # ── Pay periods and days off ──

    def periods(self):
        return {p.pay_period: (p.start_date, p.due_date, p.pay_date) for p in self.db.list_pay_periods()}

    async def test_pay_periods_can_be_added_changed_and_deleted(self):
        async with self.run_app() as pilot:
            await self.use(pilot, "=/per", "enter", "=add", "enter", "ctrl+s")
            self.assertEqual(self.periods()["6"], ("05/03/2026", "05/18/2026", "05/28/2026"))
            await self.use(pilot, "=6", "enter", "ctrl+a", "ctrl+k", "=5/4/2026", "ctrl+s")
            self.assertIsInstance(self.app.screen, records.PeriodForm)  # a Monday
            await self.use(pilot, "ctrl+a", "ctrl+k", "=5/3/2026", "down", "ctrl+a", "ctrl+k", "=5/19/2026", "ctrl+s")
            self.assertEqual(self.periods()["6"], ("05/03/2026", "05/19/2026", "05/28/2026"))
            await self.use(pilot, "=6", "enter", "ctrl+d", "y")
            self.assertNotIn("6", self.periods())
            await self.use(pilot, "=year", "enter", "enter", "y")
            self.assertEqual(self.periods(), {})

    async def test_a_whole_number_comes_before_longer_ones(self):
        self.db.create_pay_period("14", "08/23/2026", "09/07/2026", "09/17/2026")
        async with self.run_app() as pilot:
            await self.use(pilot, "=/per", "enter", "=4")
            self.assertEqual(self.shown(), ["4"])
            await self.use(pilot, "ctrl+a", "ctrl+k", "=1")
            self.assertEqual(self.shown(), ["14"])
        self.db.create_pay_period("1", "02/22/2026", "03/09/2026", "03/19/2026")
        self.assertEqual([line.id for line in timesheet.period_lines(self.app.pay_table(), "1")], ["1", "14"])

    async def test_restore_adds_only_what_is_missing(self):
        starter = SocksDatabase(str(self.home / "starter.db"))
        starter.ensure_schema()
        starter.create_pay_period("4", "01/04/2026", "01/15/2026", "01/30/2026")
        starter.create_pay_period("6", "05/03/2026", "05/18/2026", "05/28/2026")
        for date in ("04/08/2026", "12/25/2026"):
            starter.create_invalid_date(date)
        async with self.run_app() as pilot:
            await self.use(pilot, "=/per", "enter", "=restore", "enter")
            self.assertEqual({n: dates[0] for n, dates in self.periods().items()},
                             {"4": "04/05/2026", "5": "04/19/2026", "6": "05/03/2026"})
            await self.use(pilot, "=restore")
            self.assertEqual(self.shown(), [])
            await self.use(pilot, "escape", "=/day", "enter", "=restore", "enter")
            self.assertEqual(self.db.list_invalid_dates(), ["04/08/2026", "12/25/2026"])

    async def test_days_off_can_be_added_and_deleted(self):
        async with self.run_app() as pilot:
            await self.use(pilot, "=/day", "enter", "=4/10/2026", "enter")
            self.assertEqual(self.db.list_invalid_dates(), ["04/08/2026", "04/10/2026"])
            await self.use(pilot, "=4/10/2026", "enter", "n")
            self.assertEqual(len(self.db.list_invalid_dates()), 2)
            await self.use(pilot, "enter", "y")
            self.assertEqual(self.db.list_invalid_dates(), ["04/08/2026"])
            await self.use(pilot, "=2/30/2026")
            self.assertEqual(self.shown(), [])
            await self.use(pilot, "ctrl+a", "ctrl+k", "=year", "enter", "enter", "y")
            self.assertEqual(self.db.list_invalid_dates(), [])

    def test_a_date_without_a_year_puts_the_coming_one_first(self):
        today = dt.date(2026, 12, 23)
        self.assertEqual(records._typed_dates("1/4", today), [dt.date(2027, 1, 4), dt.date(2026, 1, 4)])
        self.assertEqual(records._typed_dates("12/25", today), [dt.date(2026, 12, 25), dt.date(2027, 12, 25)])

    # ── Saved timesheets, settings and updates ──

    async def test_saved_timesheets_can_be_opened_and_deleted(self):
        places.timesheets().mkdir()
        file = places.timesheets() / "Nadia_De_La_Cruz_Timesheet_4_2026.pdf"
        file.write_bytes(b"%PDF-")
        async with self.run_app() as pilot:
            with patch.object(tui.os, "startfile", create=True) as opened:
                await self.use(pilot, "=/time", "enter", "=nadia", "enter")
            opened.assert_called_once_with(file)
            self.assertEqual(self.shown(), [NADIA])
            await self.use(pilot, "ctrl+d", "n")
            self.assertTrue(file.exists())
            await self.use(pilot, "ctrl+d", "y")
            self.assertFalse(file.exists())

    async def test_the_pay_period_setting_is_saved(self):
        async with self.run_app() as pilot:
            await self.use(pilot, "=/set", "enter", "down", "enter")
            self.assertFalse(self.db.prints_period_dates())
            await self.use(pilot, "up", "enter")
            self.assertTrue(self.db.prints_period_dates())

    def release(self):
        return updates.Release("9.0.0", "https://example.test/SocksSetup.exe", 6, "", ("Faster timesheets.",))

    async def test_an_update_is_installed_only_when_asked(self):
        with patch.dict(os.environ, {"SOCKS_PRETEND_VERSION": "1.0.0"}), \
             patch.object(updates, "check_soon"), \
             patch.object(updates, "known", return_value=self.release()), \
             patch.object(updates, "check_now", return_value=self.release()), \
             patch.object(updates, "download", side_effect=[updates.UpdateError("No."), Path("SocksSetup.exe")]), \
             patch.object(updates, "start_installer") as install:
            async with self.run_app() as pilot:
                self.assertIn("9.0.0 is out", self.text("#update"))
                await self.use(pilot, "=/up", "enter")
                self.assertIn("Faster timesheets.", self.text("#news"))
                install.assert_not_called()
                await self.use(pilot, "enter")  # the download fails, and Socks keeps going
                self.assertEqual(self.text("#news"), "No.")
                install.assert_not_called()
                await self.use(pilot, "enter")
                install.assert_called_once_with(Path("SocksSetup.exe"), reopen="cmd")

    async def test_without_internet_the_update_page_says_so(self):
        with patch.object(updates, "check_now", return_value=None):
            async with self.run_app() as pilot:
                self.assertEqual(self.text("#update"), "")
                await self.use(pilot, "=/up", "enter")
                self.assertIn("Couldn't reach GitHub", self.text("#news"))

    # ── The app itself ──

    async def test_ctrl_c_quits_on_the_second_press(self):
        async with self.run_app() as pilot:
            await self.use(pilot, "ctrl+c")
            self.assertTrue(self.app.is_running)
            self.assertFalse(self.app._exit)
            await pilot.press("ctrl+c")
            self.assertTrue(self.app._exit)

    async def test_every_command_opens(self):
        with patch.object(updates, "check_now", return_value=None):
            async with self.run_app() as pilot:
                for name, _ in tui._COMMANDS[:-1]:
                    with self.subTest(name=name):
                        await self.use(pilot, f"={name}", "enter")
                        self.assertNotIsInstance(self.app.screen, tui.Home)
                        await self.use(pilot, "escape")
                        self.assertIsInstance(self.app.screen, tui.Home)

    async def test_the_mouse_works_too(self):
        async with self.run_app() as pilot:
            await self.start(pilot)
            await pilot.click("#yes")
            await pilot.pause()
            await pilot.click("#day-1")
            await pilot.pause()
            await pilot.click("#what", offset=(4, 0))
            await pilot.pause()
            self.assertEqual(self.app.screen.answers, {1: {"day": 1, "kind": "missed"}})

    async def test_a_small_window_still_works(self):
        app = tui.SocksApp()
        async with app.run_test(size=(40, 12)) as pilot:
            await self.use(pilot, "=nad", "enter", "=4", "enter", "n")
            self.assertIsInstance(app.screen, timesheet.Result)


SOCKS = (
    ("Shawn Evans", 1, 1), ("Shanice Cole", 6, 2), ("Theo Marchetti", 5, 2),
    (NADIA, 0, 1), ("socks", 3, 0), ("Mary-Jane O'Neil", 2, 3),
)


class SockTests(unittest.TestCase):
    def test_a_name_gets_the_sock_it_has_on_the_web(self):
        # Worked out with hash() from frontend/src/Sock.tsx.
        for name, yarn, pattern in SOCKS:
            with self.subTest(name=name):
                self.assertEqual(picked(name), (yarn, pattern))
        self.assertEqual(picked("  SHAWN Evans "), picked("shawn evans"))

    def test_every_sock_fills_its_place(self):
        for name in "abcdefghijklmnopqrstuvwxyz":
            lines = sock(name).plain.split("\n")
            self.assertEqual([len(line) for line in lines], [WIDTH] * ROWS)


if __name__ == "__main__":
    unittest.main()
