"""The downloaded programs: where they keep files, the start menu, and the window."""

import json
import os
import re
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from tests.support import guide
from app import menu
from src.objects.pay_table import PayTable
from src.utils import places
from src.utils.database import SocksDatabase


class TempFolder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()


class PlacesTests(TempFolder):
    def test_source_folder_keeps_everything_inside_it(self):
        with patch.dict(os.environ, {"SOCKS_HOME": ""}):
            self.assertEqual(places.database(), places.ROOT / "resources" / "database" / "socks.db")
            self.assertEqual(places.timesheets(), places.ROOT / "timesheets")
        self.assertTrue(places.template_pdf().is_file())
        self.assertTrue(places.starter_database().is_file())

    def test_downloaded_programs_never_write_beside_themselves(self):
        with patch.dict(os.environ, {"SOCKS_HOME": ""}), patch.object(places, "PACKAGED", True):
            for path in (places.database(), places.timesheets()):
                self.assertFalse(path.is_relative_to(places.ROOT), path)

    def test_chosen_home_holds_both(self):
        with patch.dict(os.environ, {"SOCKS_HOME": str(self.home)}):
            self.assertEqual(places.database(), self.home / "socks.db")
            self.assertEqual(places.timesheets(), self.home / "timesheets")


class StartMenuTests(TempFolder):
    def setUp(self):
        super().setUp()
        tables = (guide.Tables.pay_table, guide.Tables.schedule_table)
        for table in tables:
            keep = patch.object(table, "_value_", None)
            keep.start()
            self.addCleanup(keep.stop)
        home = patch.dict(os.environ, {"SOCKS_HOME": str(self.home)})
        home.start()
        self.addCleanup(home.stop)

    def run_menu(self, *typed):
        out = StringIO()
        with patch("builtins.input", side_effect=typed), redirect_stdout(out), \
             patch.object(menu.timesheet, "get_ready"):
            menu.main()
        return out.getvalue()

    def add_employee(self):
        schedule = [[] for _ in range(7)]
        schedule[1] = [("9:00AM", "5:00PM")]
        SocksDatabase().create_employee("Test Person", schedule, "12345678", "20")

    def test_first_start_makes_the_database_and_says_what_to_do(self):
        text = self.run_menu("1", "q")
        self.assertTrue((self.home / "socks.db").is_file())
        self.assertIn("no employees yet", text)

    def test_b_at_the_first_question_comes_back_to_the_start_menu(self):
        self.run_menu("q")
        self.add_employee()
        text = self.run_menu("1", "nobody", "here", "b", "1", "b", "q")
        self.assertIn("then 3 (New Employee), to add someone.", text)
        self.assertNotIn("Already at the first step", text)
        self.assertEqual(text.count("Make a timesheet"), 3)

    def test_missed_days_do_not_reach_the_next_timesheet(self):
        self.run_menu("q")
        self.add_employee()
        period = SocksDatabase().list_pay_periods()[0]
        monday = next(
            f"{date:%m/%d}" for date in PayTable(SocksDatabase()).get_period_dates(
                f"{PayTable.str_to_datetime(period.start_date):%Y-%m-%d}")
            if date.weekday() == 0
        )
        who = ("1", "test", "person", "n", str(period.pay_period))
        self.run_menu(*who, "y", "y", monday, "n", "q")
        self.assertTrue(guide.Tables.schedule_table.value.get_missed_days("test person"))
        self.run_menu(*who, "n", "q")
        self.assertFalse(guide.Tables.schedule_table.value.get_missed_days("test person"))

    def test_the_pay_period_setting_is_saved_and_shown(self):
        text = self.run_menu("4", "9", "2", "4", "b", "q")
        self.assertIn("Saved.", text)
        self.assertFalse(SocksDatabase().prints_period_dates())
        shown = re.findall(r"(.*)  \(now\)", re.sub(r"\x1b\[\d+m", "", text))
        self.assertRegex(shown[0], r"1  \d+: \S+ - \S+$")
        self.assertRegex(shown[1], r"2  \d+$")
        self.run_menu("4", "1", "q")
        self.assertTrue(SocksDatabase().prints_period_dates())

    def test_q_in_crud_comes_back_and_exit_leaves(self):
        self.assertEqual(self.run_menu("2", "q", "q").count("Make a timesheet"), 2)
        self.assertEqual(self.run_menu("2", "exit()").count("Make a timesheet"), 1)


@unittest.skipUnless(sys.platform == "win32", "The window is for Windows")
class WindowTests(TempFolder):
    def setUp(self):
        super().setUp()
        from desktop import window
        self.window = window

    def test_size_and_colors_are_remembered(self):
        path = self.home / "window.json"
        memory = self.window.Memory(path)
        memory.width, memory.height = 700, 600
        self.assertTrue(memory.set_colors("#5f1430", "#191317"))
        memory.save()
        again = self.window.Memory(path)
        self.assertEqual((again.width, again.height, again.page), (700, 600, "#191317"))

    def test_bad_memory_is_ignored(self):
        path = self.home / "window.json"
        for text in ("", "[]", "{}", json.dumps({"width": "wide"})):
            with self.subTest(text=text):
                path.write_text(text, encoding="utf-8")
                self.assertFalse(self.window.Memory(path).maximized)
        self.assertFalse(self.window.Memory(path).set_colors("red", "#191317"))

    def test_window_fits_a_small_screen(self):
        with patch.object(self.window.windows, "room_on_screen", return_value=(1024, 560)):
            memory = self.window.Memory(self.home / "none.json")
        self.assertEqual((memory.width, memory.height), (1024, 560))

    def test_only_saved_timesheets_can_be_opened(self):
        sheets = self.home / "timesheets"
        sheets.mkdir()
        (sheets / "Person_Timesheet_4.pdf").write_bytes(b"%PDF")
        (self.home / "secret.pdf").write_bytes(b"%PDF")
        shell = self.window.Shell("http://127.0.0.1:1/", None)
        with patch.dict(os.environ, {"SOCKS_HOME": str(self.home)}), \
             patch.object(self.window.os, "startfile") as opened, \
             patch.object(self.window.windows, "say") as say:
            for name in ("../secret.pdf", str(self.home / "secret.pdf"), "nope.pdf", None):
                shell.open_timesheet(name)
            opened.assert_not_called()
            self.assertEqual(say.call_count, 4)
            shell.open_timesheet("Person_Timesheet_4.pdf")
            opened.assert_called_once_with(sheets / "Person_Timesheet_4.pdf")
            # With no PDF program, the browser gets an address that leads to the same file.
            (sheets / "50% of #1.pdf").write_bytes(b"%PDF")
            opened.side_effect = OSError()
            with patch.object(self.window.webbrowser, "open") as browser:
                shell.open_timesheet("50% of #1.pdf")
            browser.assert_called_once_with("http://127.0.0.1:1/timesheets/50%25%20of%20%231.pdf")

    def test_opening_socks_again_is_heard_even_after_something_went_wrong(self):
        first, calls, heard = self.window.windows.OnlyOne(self.home / "socks.db"), [], threading.Event()

        def forward():
            calls.append(1)
            if len(calls) == 1:  # no window yet
                raise AttributeError("'NoneType' object has no attribute 'Handle'")
            heard.set()

        with self.assertLogs("socks", "ERROR"):
            first.when_called(forward)
            deadline = time.monotonic() + 5
            while not heard.is_set() and time.monotonic() < deadline:
                first.call_the_first()
                time.sleep(0.05)
        self.assertTrue(heard.is_set())

    def test_server_answers_on_another_port_when_its_own_is_taken(self):
        from desktop.server import Server
        first = Server(0)
        port = int(first.url.rsplit(":", 1)[1].strip("/"))
        second = Server(port)
        self.assertNotEqual(first.url, second.url)
        first._socket.close()
        second._socket.close()
