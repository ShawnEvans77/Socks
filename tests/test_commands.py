"""Socks without its interface: SocksCmd make "shawn evans" and the lists."""

import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfReader

from app import commands, menu
from src import services
from src.constants.version import VERSION
from src.utils import places
from src.utils.database import SocksDatabase
from web.app import create_app

SCHEDULE = [[], [("9AM", "12PM")], [], [("1PM", "4PM")], [("12PM", "2PM"), ("2:15PM", "3:15PM")], [], []]


class CommandTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        for change in (
            patch.dict(os.environ, {"SOCKS_HOME": str(self.home)}),
            patch.object(places, "starter_database", return_value=self.home / "starter.db"),
        ):
            change.start()
            self.addCleanup(change.stop)
        self.db = SocksDatabase()
        self.db.ensure_schema()
        self.db.create_employee("Nadia de la Cruz", SCHEDULE, "90000001")
        self.db.create_employee("Theo Marchetti", SCHEDULE, None)
        self.db.create_pay_period("4", "04/05/2026", "04/20/2026", "04/30/2026")
        self.db.create_pay_period("5", "04/19/2026", "05/04/2026", "05/14/2026")
        self.db.create_invalid_date("04/08/2026")

    def run_command(self, *arguments):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = commands.run(list(arguments))
        return code, out.getvalue(), err.getvalue()

    def test_make_is_the_same_as_the_web_app(self):
        code, printed, _ = self.run_command(
            "make", "nadia", "de la", "cruz", "--period", "4/10", "--missed", "4/6",
            "--hours", "4/10=9-5", "4/13/2026=9-1230,1:30-5")
        self.assertEqual(code, 0)
        app = create_app(None, None, self.home / "web", starter_path=self.home / "none.db")
        web = app.test_client().post("/api/timesheet", json={
            "employee": "Nadia de la Cruz", "period": "4", "changes": "some", "answers": [
                {"day": 1, "kind": "missed"},
                {"day": 5, "kind": "custom", "times": ["9 AM", "5 PM", "", ""]},
                {"day": 8, "kind": "custom", "times": ["9 AM", "12:30 PM", "1:30 PM", "5 PM"]},
            ]}).json
        self.assertIn(f"{web['total']:g} hours (", printed)
        self.assertIn(str(places.timesheets() / web["file"]), printed)
        ours, theirs = (
            PdfReader(folder / web["file"]).pages[0].extract_text()
            for folder in (places.timesheets(), self.home / "web"))
        self.assertEqual(ours, theirs)

    def test_the_current_period_is_used_when_none_is_named(self):
        with patch.object(services, "current_pay_period", return_value=5):
            self.assertIn("pay period 5", self.run_command("make", "nadia de la cruz")[1])

    def test_what_is_wrong_is_said_and_nothing_is_made(self):
        for arguments, problem in (
            (("nobody",), "isn't in Socks"),
            (("theo marchetti", "--period", "4"), "needs an EMPLID"),
            (("nadia de la cruz",), "Today isn't in a saved pay period"),
            (("nadia de la cruz", "--period", "9"), "no pay period 9"),
            (("nadia de la cruz", "--period", "2026"), "no pay period"),
            (("nadia de la cruz", "--period", "apr"), "more than one"),
            (("nadia de la cruz", "--period", "4", "--missed", "4/7"), "Nothing was scheduled"),
            (("nadia de la cruz", "--period", "4", "--missed", "4/8"), "Nothing was scheduled"),
            (("nadia de la cruz", "--period", "4", "--missed", "4/20"), "isn't a date in this pay period"),
            (("nadia de la cruz", "--period", "4", "--missed", "4/6", "--hours", "4/6=9-5"), "two answers"),
            (("nadia de la cruz", "--period", "4", "--hours", "4/6"), "Enter the hours"),
            (("nadia de la cruz", "--period", "4", "--hours", "4/6=9"), "Hours are written like"),
            (("nadia de la cruz", "--period", "4", "--hours", "4/6=1-2,3-4,5-6"), "at most two shifts"),
        ):
            with self.subTest(arguments=arguments), \
                 patch.object(services, "current_pay_period", return_value=None):
                code, printed, said = self.run_command("make", *arguments)
                self.assertEqual((code, printed), (1, ""))
                self.assertIn(problem, said)
        self.assertFalse(places.timesheets().exists())

    def test_the_lists(self):
        self.assertEqual(self.run_command("employees")[1], "Nadia de la Cruz\nTheo Marchetti\n")
        self.assertIn(" 4  Apr 5, 2026 to Apr 18, 2026", self.run_command("periods")[1])
        self.assertEqual(self.run_command("timesheets"), (0, "", ""))

    def test_without_a_terminal_it_explains_itself_instead_of_waiting(self):
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(menu.start([]), 2)
        self.assertIn("make", out.getvalue())

    def test_version(self):
        out = StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit) as ended:
            commands.run(["--version"])
        self.assertEqual((ended.exception.code, out.getvalue()), (0, f"Socks {VERSION}\n"))


class PeriodSearchTests(unittest.TestCase):
    """The same cases as frontend/src/period.test.ts, and dates with a year."""

    CHOICES = [
        {"number": 22, "start": "2026-12-13", "range": "Dec 13, 2026 to Dec 26, 2026"},
        {"number": 21, "start": "2026-11-29", "range": "Nov 29, 2026 to Dec 12, 2026"},
        {"number": 2, "start": "2026-03-08", "range": "Mar 8, 2026 to Mar 21, 2026"},
    ]

    def test_numbers_dates_and_months(self):
        for typed, found in (
            ("", [22, 21, 2]), ("2", [22, 21, 2]), ("22", [22]), ("#21", [21]), ("12/3", [21]),
            ("12/13", [22]), ("12/", [22, 21]), ("12/13/2026", [22]), ("12/13/2027", []),
            ("dec", [22, 21]), ("Mar", [2]), ("9", []), ("soon", []),
        ):
            with self.subTest(typed=typed):
                self.assertEqual(
                    [choice["number"] for choice in services.matching_periods(typed, self.CHOICES)], found)


if __name__ == "__main__":
    unittest.main()
