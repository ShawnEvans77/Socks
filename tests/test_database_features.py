import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.support import (
    DuplicateError,
    ScheduleTable,
    SocksDatabase,
    ValidationError,
    weekly_schedule,
)
from src.utils.database import normalize_shift_segments


class DatabaseFeatureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = SocksDatabase(str(Path(self.tmp.name) / "socks.db"))
        self.db.ensure_schema()

    def tearDown(self):
        self.tmp.cleanup()

    def test_employee_split_schedule_and_emplid_persist_in_sqlite(self):
        schedule = weekly_schedule()
        schedule[4] = [("12pm", "2PM"), ("2:15 pm", "3:15pm")]

        self.db.create_employee("Shawn Evans", schedule, "90000001")
        employee = SocksDatabase(self.db.path).list_employees()[0]

        self.assertEqual(employee.name, "Shawn Evans")
        self.assertEqual(employee.emplid, "90000001")
        self.assertEqual(employee.dept_number, "885-54")
        self.assertEqual(employee.schedule[4], (("12PM", "2PM"), ("2:15PM", "3:15PM")))

    def test_department_details_are_persisted_and_validated(self):
        self.db.create_employee(
            "Shawn Evans", weekly_schedule(), "90000001", "20", " Math  Department ", "700-12", "0042")
        details = lambda: [(e.department, e.dept_number, e.extension) for e in self.db.list_employees()]
        self.assertEqual(details(), [("Math Department", "700-12", "0042")])
        self.db.set_employee_department("shawn evans", "Biology")
        self.db.set_employee_dept_number("shawn evans", "81")
        self.db.set_employee_extension("shawn evans", "718-951-5821")
        self.assertEqual(details(), [("Biology", "81", "718-951-5821")])

        for invalid in ("", "abc", "１２３", "54-", "-54", "5 4", "1" * 16):
            with self.subTest(number=invalid):
                with self.assertRaises(ValidationError):
                    self.db.set_employee_dept_number("Shawn Evans", invalid)
                with self.assertRaises(ValidationError):
                    self.db.set_employee_extension("Shawn Evans", invalid)
        for invalid in (" ", "x" * 41):
            with self.subTest(name=invalid), self.assertRaises(ValidationError):
                self.db.set_employee_department("Shawn Evans", invalid)
        self.assertEqual(details(), [("Biology", "81", "718-951-5821")])

    def test_budgets_from_version_1_1_become_department_numbers(self):
        path = str(Path(self.tmp.name) / "version_1_1.db")
        con = sqlite3.connect(path)
        con.executescript("""
            CREATE TABLE employees(
                employee_id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                emplid TEXT UNIQUE, budget INTEGER NOT NULL DEFAULT 54,
                pay_rate TEXT NOT NULL DEFAULT '19.12');
            INSERT INTO employees VALUES(1, 'Shawn Evans', '90000001', 54, '19.12');
            INSERT INTO employees VALUES(2, 'Ada Lovelace', NULL, 72, '25.00');
        """)
        con.close()
        old = SocksDatabase(path)
        for _ in range(2):  # Running the migration again changes nothing.
            old.ensure_schema()
            self.assertEqual(
                [(e.name, e.emplid, e.pay_rate, e.department, e.dept_number, e.extension)
                 for e in old.list_employees()],
                [("Shawn Evans", "90000001", "19.12", "Learning Center", "885-54", "5821"),
                 ("Ada Lovelace", None, "25.00", "Learning Center", "885-72", "5821")])
            old.set_employee_dept_number("Ada Lovelace", "885-72")

    def test_legacy_employee_table_gets_default_details(self):
        legacy_path = str(Path(self.tmp.name) / "legacy_employees.db")
        con = sqlite3.connect(legacy_path)
        try:
            con.execute(
                "CREATE TABLE employees(employee_id INTEGER PRIMARY KEY, name TEXT, emplid TEXT)"
            )
            con.execute("INSERT INTO employees VALUES(1, 'Shawn Evans', '90000001')")
            con.commit()
        finally:
            con.close()

        legacy_db = SocksDatabase(legacy_path)
        legacy_db.ensure_schema()
        self.assertEqual(legacy_db.list_employees()[0].dept_number, "885-54")
        # Existing employees keep the rate that used to be hard-coded.
        self.assertEqual(legacy_db.list_employees()[0].pay_rate, "19.12")
        legacy_db.ensure_schema()  # Running the migration again changes nothing.
        self.assertEqual(legacy_db.list_employees()[0].pay_rate, "19.12")

    def test_schema_check_leaves_a_healthy_database_alone(self):
        self.db.create_pay_period("1", "04/05/2026", "04/20/2026", "04/30/2026")
        self.db.create_invalid_date("05/25/2026")
        before = Path(self.db.path).read_bytes()
        self.db.ensure_schema()
        self.assertEqual(Path(self.db.path).read_bytes(), before)

    def test_schema_check_still_repairs_old_tables(self):
        con = sqlite3.connect(self.db.path)
        try:
            con.executescript("""
                DROP TABLE payroll_schedule;
                CREATE TABLE payroll_schedule(
                    pay_period TEXT, start_date TEXT, end_date TEXT, due_date TEXT, pay_date TEXT);
                INSERT INTO payroll_schedule VALUES
                    ('2', '2026-04-19', '2026-05-02', '', ''), ('1', '04/05/2026', '04/18/2026', '', ''),
                    ('1', '04/05/2026', '04/18/2026', '', '');
            """)
        finally:
            con.close()
        self.db.ensure_schema()
        self.assertEqual(
            [(period.pay_period, period.start_date) for period in self.db.list_pay_periods()],
            [("1", "04/05/2026"), ("2", "04/19/2026")],
        )
        with self.assertRaises(DuplicateError):
            self.db.create_pay_period("1", "06/01/2026", "06/20/2026", "06/30/2026")

    def test_employee_pay_rate_is_persisted_normalized_and_validated(self):
        self.db.create_employee("Shawn Evans", weekly_schedule(), "90000001", "$20.5")
        self.assertEqual(self.db.list_employees()[0].pay_rate, "20.50")
        self.assertEqual(self.db.set_employee_pay_rate("shawn evans", "21"), "21.00")
        self.assertEqual(self.db.list_employees()[0].pay_rate, "21.00")
        self.assertEqual(self.db.set_employee_pay_rate("Shawn Evans", " $ 22.75 "), "22.75")

        for invalid in ("", "abc", "0", "0.00", "-5", "19.125", "1e3", "1000", "$"):
            with self.subTest(rate=invalid), self.assertRaises(ValidationError):
                self.db.set_employee_pay_rate("Shawn Evans", invalid)
        self.assertEqual(self.db.list_employees()[0].pay_rate, "22.75")

        with patch("src.objects.schedule_table.SocksDatabase", return_value=self.db):
            table = ScheduleTable()
        self.assertEqual(table.get_pay_rate("SHAWN EVANS"), "22.75")
        self.assertEqual(table.set_pay_rate("Shawn Evans", "23"), "23.00")
        self.assertEqual(self.db.list_employees()[0].pay_rate, "23.00")

    def test_impossible_and_overlapping_shifts_are_rejected(self):
        for segments, message in (
            ([("9AM", "9AM")], "is the same as the start time"),
            ([("5PM", "9AM")], "End time 9 AM is before the start time 5 PM."),
            ([("9AM", "12PM"), ("11AM", "2PM")], "starts at 11 AM, before the first one ends at 12 PM"),
            ([("1PM", "4PM"), ("9AM", "2PM")], "starts at 1 PM, before the first one ends at 2 PM"),
            ([("9AM", "5PM"), ("10AM", "11AM")], "before the first one ends"),
            ([("9AM", "12PM"), ("12PM", "2PM")], "ends at 12 PM. Make them one shift."),
        ):
            with self.subTest(segments=segments):
                with self.assertRaises(ValidationError) as caught:
                    normalize_shift_segments(segments)
                self.assertIn(message, str(caught.exception))

    def test_split_shifts_entered_out_of_order_are_saved_earliest_first(self):
        self.assertEqual(
            normalize_shift_segments([("2:15pm", "3:15PM"), ("12PM", "2PM")]),
            (("12PM", "2PM"), ("2:15PM", "3:15PM")),
        )

    def test_bad_weekday_names_the_day_in_the_error(self):
        schedule = weekly_schedule()
        schedule[3] = [("9AM", "12PM"), ("11AM", "1PM")]
        with self.assertRaises(ValidationError) as caught:
            self.db.create_employee("Shawn Evans", schedule, "90000001")
        self.assertTrue(str(caught.exception).startswith("Wednesday: "))
        self.assertEqual(self.db.list_employees(), [])

        self.db.create_employee("Shawn Evans", weekly_schedule(), "90000001")
        with self.assertRaises(ValidationError) as caught:
            self.db.set_employee_schedule("Shawn Evans", 5, [("3PM", "1PM")])
        self.assertTrue(str(caught.exception).startswith("Friday: "))

    def test_schedule_table_loads_employee_name_emplid_and_intervals_from_database(self):
        schedule = weekly_schedule()
        schedule[4] = [("12PM", "2PM"), ("2:15PM", "3:15PM")]
        self.db.create_employee("Shawn Evans", schedule, "90000001")

        with patch("src.objects.schedule_table.SocksDatabase", return_value=self.db):
            table = ScheduleTable()

        self.assertTrue(table.has_name(" Shawn Evans "))
        self.assertEqual(table.get_emplid("shawn evans"), "90000001")
        self.assertEqual(table.get_dept_number("shawn evans"), "885-54")
        self.assertEqual(
            table.get("shawn evans")[4],
            [("12PM", "2PM"), ("2:15PM", "3:15PM")],
        )

    def test_invalid_split_intervals_are_rejected_without_changing_saved_schedule(self):
        schedule = weekly_schedule()
        schedule[4] = [("12PM", "2PM"), ("2:15PM", "3:15PM")]
        self.db.create_employee("Shawn Evans", schedule, "90000001")

        invalid_schedules = (
            [("12PM", "2PM"), ("1:30PM", "3PM")],
            [("2PM", "1PM")],
            [("9AM", "10AM"), ("11AM", "12PM"), ("1PM", "2PM")],
        )
        for segments in invalid_schedules:
            with self.subTest(segments=segments), self.assertRaises(ValidationError):
                self.db.set_employee_schedule("Shawn Evans", 4, segments)

        employee = self.db.list_employees()[0]
        self.assertEqual(employee.schedule[4], (("12PM", "2PM"), ("2:15PM", "3:15PM")))

    def test_emplid_is_numeric_and_unique(self):
        self.db.create_employee("Shawn Evans", weekly_schedule())
        self.db.create_employee("Other Person", weekly_schedule(), "76543210")

        for invalid in ("", "abc", "１２３"):
            with self.subTest(emplid=invalid), self.assertRaises(ValidationError):
                self.db.set_employee_emplid("Shawn Evans", invalid)

        with self.assertRaises(DuplicateError):
            self.db.set_employee_emplid("Shawn Evans", "76543210")
        self.assertEqual(self.db.set_employee_emplid("Shawn Evans", "90000001"), "90000001")

    def test_legacy_weekly_schedule_migrates_to_segment_table(self):
        legacy_path = str(Path(self.tmp.name) / "legacy.db")
        con = sqlite3.connect(legacy_path)
        try:
            con.execute(
                "CREATE TABLE employees(employee_id INTEGER PRIMARY KEY, name TEXT, emplid TEXT)"
            )
            con.execute("INSERT INTO employees VALUES(1, 'Shawn Evans', '90000001')")
            con.execute(
                "CREATE TABLE employee_schedule(employee_id INTEGER, weekday INTEGER, "
                "start_time TEXT, end_time TEXT)"
            )
            con.execute(
                "INSERT INTO employee_schedule VALUES(1, 4, '12PM', '3:15PM')"
            )
            con.commit()
        finally:
            con.close()

        legacy_db = SocksDatabase(legacy_path)
        legacy_db.ensure_schema()

        employee = legacy_db.list_employees()[0]
        self.assertEqual(employee.emplid, "90000001")
        self.assertEqual(employee.dept_number, "885-54")
        self.assertEqual(employee.schedule[4], (("12PM", "3:15PM"),))
        with legacy_db.connection() as con:
            self.assertIsNone(
                con.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='employee_schedule'"
                ).fetchone()
            )

if __name__ == '__main__':
    unittest.main()
