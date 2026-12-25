"""The terminal app and the web app must make the same timesheet and offer the same tools."""

import datetime as dt
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from tests.support import (
    ScheduleTable,
    SocksDatabase,
    app_main,
    use_guide_tables,
    wrapper_module,
)

from pypdf import PdfReader

from src.constants import filenames
from src.objects.pay_table import PayTable
from src.utils.times import read_shift, read_time
from src import services
from web.app import create_app

# 04/05/2026 is a Sunday, so Mondays are 04/06 and 04/13, Thursdays 04/09 and 04/16.
SCHEDULE = [
    [], [("9AM", "12PM")], [], [("1PM", "4PM")], [("12PM", "2PM"), ("2:15PM", "3:15PM")], [], [],
]


class TerminalTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.db = SocksDatabase(str(self.folder / "socks.db"))
        self.db.ensure_schema()
        self.db.create_employee("Nadia de la Cruz", SCHEDULE, "90000001", "20.50", "Math", "700-12", "0042")
        self.db.create_pay_period("4", "04/05/2026", "04/20/2026", "04/30/2026")
        self.db.create_pay_period("5", "04/19/2026", "05/04/2026", "05/14/2026")
        self.db.create_invalid_date("04/08/2026")
        self.out = self.folder / "terminal"
        patcher = patch.object(filenames, "output_folder", str(self.out))
        patcher.start()
        self.addCleanup(patcher.stop)

    def type_in(self, action, *answers):
        """Run ``action`` with these typed answers and return what it printed."""
        output = StringIO()
        with use_guide_tables(PayTable(self.db), ScheduleTable(self.db)), \
             patch("builtins.input", side_effect=answers), redirect_stdout(output):
            action()
        return re.sub(r"\x1b\[[0-9;]*m", "", output.getvalue())

    def crud(self, method, *answers):
        wrapper = wrapper_module.Wrapper.__new__(wrapper_module.Wrapper)
        wrapper.db = self.db
        return self.type_in(getattr(wrapper, method), *answers)


    def shown_hours(self, printed):
        return re.search(r"([\d.]+) hours  \(week 1: ([\d.]+), week 2: ([\d.]+)\)", printed).groups()


class SameTimesheetTests(TerminalTestCase):
    def web_timesheet(self, **body):
        app = create_app(
            self.db.path, None, self.folder / "web", starter_path=self.folder / "none.db")
        response = app.test_client().post(
            "/api/timesheet", json={"employee": "Nadia de la Cruz", "period": "2026-04-05", **body})
        self.assertEqual(response.status_code, 200, response.json)
        return response.json

    def assert_same_pdf(self, file_name):
        terminal, web = (
            PdfReader(folder / file_name) for folder in (self.out, self.folder / "web"))
        self.assertEqual(terminal.metadata.title, web.metadata.title)
        self.assertEqual(terminal.pages[0].extract_text(), web.pages[0].extract_text())

    def test_usual_hours(self):
        printed = self.type_in(app_main.main, "Nadia de  la", "cruz", "n", "4", "n")
        web = self.web_timesheet(changes="none")
        self.assertEqual(web["file"], "Nadia_De_La_Cruz_Timesheet_4_2026.pdf")
        self.assert_same_pdf(web["file"])
        self.assertIn(f"{web['total']:g} hours  (week 1: 6, week 2: 9)", printed)
        self.assertIn("Not counted, because the college is closed: Wed, Apr 8.", printed)

    def test_uneven_minutes_are_the_same_everywhere(self):
        shift = [("12PM", "2:10PM"), ("2:20PM", "3:30PM")]
        for weekday in range(7):
            self.db.set_employee_schedule("Nadia de la Cruz", weekday, shift)
        printed = self.type_in(
            app_main.main, "nadia de la", "cruz", "n", "4", "y", "n", "n",
            "y", "04/07", "y", "12", "210p", "220p", "330p")
        self.assertIn("04/07: 12 PM to 2:10 PM, 2:20 PM to 3:30 PM, 3.33 hours", printed)
        web = self.web_timesheet(changes="none")
        # Wednesday 04/08 is a day off: 6 and 7 days of 3.33.
        self.assertEqual((web["weeks"], web["total"]), ([19.98, 23.31], 43.29))
        self.assertEqual(self.shown_hours(printed), ("43.29", "19.98", "23.31"))
        drawn = [mark["text"] for mark in web["marks"] if mark["kind"] == "text"]
        for hours in ("3.33", "19.98", "23.31", "43.29"):
            self.assertIn(hours, drawn)
        self.assert_same_pdf(web["file"])

    def test_every_kind_of_change(self):
        printed = self.type_in(
            app_main.main, "nadia de la", "cruz", "n", "4/10", "y",
            "y", "04/07", "04/08", "04/06",  # Tuesday is off and Wednesday is closed.
            "y", "2",                        # The second shift on 04/09.
            "y", "04/09", "04/10 04/13",     # 04/09 already has an answer.
            "n", "soon", "9", "5",
            "y", "9", "1230", "1:30", "5",
        )
        web = self.web_timesheet(changes="some", answers=[
            {"day": 1, "kind": "missed"},
            {"day": 4, "kind": "part", "skipped": [1]},
            {"day": 5, "kind": "custom", "times": ["9 AM", "5 PM", "", ""]},
            {"day": 8, "kind": "custom", "times": ["9 AM", "12:30 PM", "1:30 PM", "5 PM"]},
        ])
        self.assert_same_pdf(web["file"])
        self.assertIn(f"{web['total']:g} hours", printed)

    def test_last_day_of_the_period_is_still_current(self):
        with patch.object(
            app_main.services, "current_pay_period",
            lambda table: services_current(table, dt.date(2026, 4, 18)),
        ):
            printed = self.type_in(app_main._step_pay_period, "y")
        self.assertIn("Detected pay period 4", printed)

    def test_pay_period_by_number_or_date(self):
        table, fourth, fifth = PayTable(self.db), "2026-04-05", "2026-04-19"
        for typed, found in (
            ("4", [fourth]), ("04", [fourth]), ("4/18", [fourth]), ("04/19", [fifth]),
            ("4/19/2026", [fifth]), ("4/19/2027", []), ("6", []), ("12/3", []), ("soon", []), ("", []),
        ):
            with self.subTest(typed=typed):
                self.assertEqual(app_main._matching_periods(table, typed), found)

    def test_a_number_two_years_have_asks_for_a_date(self):
        self.db.create_pay_period("4", "04/04/2027", "04/19/2027", "05/13/2027")
        printed = self.type_in(app_main.main, "nadia de la", "cruz", "n", "4", "4/10/2027", "n")
        self.assertIn("Type a date in it with the year, such as 04/04/2027.", printed)
        self.assertTrue((self.out / "Nadia_De_La_Cruz_Timesheet_4_2027.pdf").is_file())

    def test_the_whole_name_can_be_typed_at_the_first_name(self):
        for first, last in (("nadia de la cruz", ""), ("", "nadia de la  cruz")):
            with self.subTest(first=first):
                printed = self.type_in(app_main.main, first, last, "n", "4", "n")
                self.assertIn("Welcome, Nadia De La Cruz!", printed)
                self.assertEqual(self.shown_hours(printed), ("15", "6", "9"))

    def test_a_missing_emplid_can_be_given_for_an_accented_name(self):
        self.db.create_employee("Élodie Ng", SCHEDULE)
        printed = self.type_in(app_main.main, "élodie", "ng", "90000009", "n", "4", "n")
        self.assertIn("EMPLID saved", printed)
        self.assertEqual(self.db.list_employees()[1].emplid, "90000009")

    def while_answering(self, change):
        """Make a timesheet, with ``change`` happening in the window halfway through."""
        period = app_main._step_pay_period

        def step():
            change()
            return period()

        with patch.object(app_main, "_step_pay_period", step):
            return self.type_in(app_main.main, "nadia de la", "cruz", "n", "4", "n")

    def test_someone_deleted_halfway_is_explained(self):
        printed = self.while_answering(lambda: self.db.delete_employee("Nadia de la Cruz"))
        self.assertIn("Nadia De La Cruz isn't in Socks anymore.", printed)

    def test_a_schedule_changed_halfway_prints_the_hours_of_the_pdf(self):
        printed = self.while_answering(
            lambda: self.db.set_employee_schedule("Nadia de la Cruz", 1, [("9AM", "5PM")]))
        self.assertEqual(self.shown_hours(printed), ("15", "6", "9"))
        text = PdfReader(self.out / "Nadia_De_La_Cruz_Timesheet_4_2026.pdf").pages[0].extract_text()
        self.assertIn("15", text.split())

    def test_a_pdf_that_cannot_be_saved_is_explained(self):
        with patch.object(app_main, "write_over", side_effect=PermissionError):
            printed = self.type_in(app_main.main, "nadia de la", "cruz", "n", "4", "n")
        self.assertIn("open in another program", printed)

    def test_a_missing_template_is_explained(self):
        with patch.object(app_main.places, "template_pdf", return_value=self.folder / "gone.pdf"):
            printed = self.type_in(app_main.main, "nadia de la", "cruz", "n", "4", "n")
        self.assertIn("The blank timesheet PDF is missing", printed)

    def test_a_period_without_dates_says_nothing_about_them(self):
        with self.db.connection() as con:
            con.execute("UPDATE payroll_schedule SET due_date='', pay_date=''")
        printed = self.type_in(app_main.main, "nadia de la", "cruz", "n", "4", "n")
        self.assertIn("Saved", printed)
        self.assertNotIn("due on", printed)
        self.assertNotIn("paid on", printed)

    def test_on_its_own_there_is_nothing_before_the_first_question(self):
        printed = self.type_in(app_main.main, "b", "nadia de la", "cruz", "n", "4", "n")
        self.assertIn("Already at the first step.", printed)


services_current = services.current_pay_period


class TypedTimeTests(unittest.TestCase):
    """The same cases as frontend/src/time.test.ts."""

    def test_shifts(self):
        for start, end, *stored in (
            ("9", "5", "9AM", "5PM"), ("1", "4", "1PM", "4PM"), ("12", "3", "12PM", "3PM"),
            ("7", "11", "7AM", "11AM"), ("8", "12", "8AM", "12PM"), ("11", "12", "11AM", "12PM"),
            ("10", "7", "10AM", "7PM"), ("5", "845", "5PM", "8:45PM"), ("6", "9", "6PM", "9PM"),
            ("8", "8", "8AM", "8PM"), ("9", "930", "9AM", "9:30AM"),
            ("12", "1230", "12PM", "12:30PM"), ("9a", "5p", "9AM", "5PM"),
            ("9am", "215p", "9AM", "2:15PM"), ("9 A.M.", "5 P.M.", "9AM", "5PM"),
            ("930", "12:30", "9:30AM", "12:30PM"), ("9.30", "noon", "9:30AM", "12PM"),
            ("09:00", "14:00", "9AM", "2PM"), ("0930", "1430", "9:30AM", "2:30PM"),
            (" 9 am ", "2:15pm", "9AM", "2:15PM"), ("5am", "7", "5AM", "7AM"),
            ("7pm", "9", "7PM", "9PM"), ("6", "2pm", "6AM", "2PM"), ("9", "11pm", "9AM", "11PM"),
        ):
            with self.subTest(start=start, end=end):
                self.assertEqual(read_shift(start, end), tuple(stored))

    def test_not_times(self):
        for text in ("soon", "25", "9:60", "13pm", "0", "9:5", "12345", "", "9-5", "１２"):
            with self.subTest(text=text):
                self.assertIsNone(read_time(text))


class CrudMatchesWebTests(TerminalTestCase):
    def test_restore_adds_only_what_is_missing(self):
        starter = SocksDatabase(str(self.folder / "starter.db"))
        starter.ensure_schema()
        starter.create_pay_period("4", "01/04/2026", "01/15/2026", "01/30/2026")
        starter.create_pay_period("6", "05/03/2026", "05/18/2026", "05/28/2026")
        for date in ("04/08/2026", "12/25/2026"):
            starter.create_invalid_date(date)

        with patch.object(wrapper_module.places, "starter_database", return_value=starter.path):
            self.assertIn("12/25/2026", self.crud("restore_invalid_dates", "n"))
            self.assertEqual(self.db.list_invalid_dates(), ["04/08/2026"])
            self.crud("restore_invalid_dates", "y")
            self.crud("restore_pay_periods", "y")
            self.assertIn("No standard", self.crud("restore_pay_periods"))
        self.assertEqual(self.db.list_invalid_dates(), ["04/08/2026", "12/25/2026"])
        self.assertEqual(
            {p.pay_period: p.start_date for p in self.db.list_pay_periods()},
            {"4": "04/05/2026", "5": "04/19/2026", "6": "05/03/2026"})

    def test_emplid_can_be_changed(self):
        self.db.create_employee("Theo Marchetti", SCHEDULE, "90000002")
        self.crud("update_employee_emplid", "theo marchetti", "90000001", "abc", "90000003")
        self.assertEqual(
            {e.name: e.emplid for e in self.db.list_employees()},
            {"Nadia de la Cruz": "90000001", "Theo Marchetti": "90000003"})

    def test_enter_takes_a_department_named_b(self):
        self.db.set_employee_department("Nadia de la Cruz", "B")
        self.crud("create_employee", "Priya", "Raman", "90000004", "", "", "", "", *"nnnnnnn", "save")
        self.assertEqual(self.db.list_employees()[-1].department, "B")

    def test_employees_can_be_renamed_and_deleted(self):
        self.db.create_employee("Theo Marchetti", SCHEDULE, "90000002")
        self.crud("rename_employee", "theo marchetti", "nadia de la", "cruz", "Theo", "Van Rossi")
        self.assertEqual(self.db.list_employees()[1].last, "Van Rossi")
        names = lambda: [e.name for e in self.db.list_employees()]
        self.assertEqual(names(), ["Nadia de la Cruz", "Theo Van Rossi"])
        self.crud("delete_employee", "theo van rossi", "n")
        self.assertEqual(len(names()), 2)
        self.crud("delete_employee", "theo van rossi", "y")
        self.assertEqual(names(), ["Nadia de la Cruz"])

    def test_a_name_still_on_saved_timesheets_is_not_given_to_someone_else(self):
        self.out.mkdir()
        (self.out / "Theo_Marchetti_Timesheet_4_2026.pdf").write_bytes(b"%PDF")
        self.crud("create_employee", "Theo", "Marchetti", "90000002", *[""] * 4, *["n"] * 7, "save")
        self.assertEqual(self.db.list_employees()[-1].file_name, "Theo_Marchetti_2")
        (self.out / "Theo_Rossi_Timesheet_4_2026.pdf").write_bytes(b"%PDF")
        self.crud("rename_employee", "theo marchetti", "Theo", "Rossi")
        self.assertEqual(self.db.list_employees()[-1].file_name, "Theo_Rossi_2")

    def test_enter_takes_the_filled_in_pay_period(self):
        self.crud("create_pay_period", "", "", "", "")
        saved = next(p for p in self.db.list_pay_periods() if p.pay_period == "6")
        self.assertEqual(
            (saved.start_date, saved.due_date, saved.pay_date),
            ("05/03/2026", "05/18/2026", "05/28/2026"))
        self.crud("update_pay_period", "6", "", "05/19/2026", "")
        saved = next(p for p in self.db.list_pay_periods() if p.pay_period == "6")
        self.assertEqual(
            (saved.start_date, saved.due_date, saved.pay_date),
            ("05/03/2026", "05/19/2026", "05/28/2026"))

    def test_a_number_two_years_have_asks_for_its_start(self):
        self.db.create_pay_period("4", "04/04/2027", "04/19/2027", "05/13/2027")
        starts = lambda: {p.start_date: p.due_date for p in self.db.list_pay_periods()}
        self.crud("update_pay_period", "4", "04/19/2026", "04/04/2027", "", "04/20/2027", "")
        self.assertEqual(starts(), {
            "04/05/2026": "04/20/2026", "04/04/2027": "04/20/2027", "04/19/2026": "05/04/2026"})
        self.crud("delete_pay_period", "n", "4", "04/05/2026", "y")
        self.assertEqual(list(starts()), ["04/04/2027", "04/19/2026"])
        self.assertIn("Pay period 9 does not exist.", self.crud("delete_pay_period", "n", "9"))

    def test_new_employee_defaults_and_short_times(self):
        self.crud(
            "create_employee", "Priya", "Raman", "90000004", "", "", "", "",
            "n", "y", "9", "5", "n", "n", "n", "n", "n", "n", "save")
        priya = next(e for e in self.db.list_employees() if e.name == "Priya Raman")
        self.assertEqual((priya.department, priya.dept_number, priya.extension, priya.pay_rate),
            ("Math", "700-12", "0042", "19.12"))
        self.assertEqual(priya.schedule[1], (("9AM", "5PM"),))

    def test_saved_timesheets_can_be_listed_and_deleted(self):
        self.assertIn("No saved timesheets", self.crud("delete_timesheet"))
        self.out.mkdir()
        file = self.out / "Nadia_De_La_Cruz_Timesheet_4_2026.pdf"
        file.write_bytes(b"%PDF-")
        self.assertIn(file.name, self.crud("read_timesheets"))
        self.crud("delete_timesheet", "2", "1", "n")
        self.assertTrue(file.exists())
        self.crud("delete_timesheet", "1", "y")
        self.assertFalse(file.exists())
