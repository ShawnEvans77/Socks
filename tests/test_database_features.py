import math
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
from src.utils.database import (
    Employee,
    NotFoundError,
    add_hours,
    day_hours,
    normalize_shift_segments,
    parse_pay_rate,
)
from src.utils.times import _stored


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
            self.db.create_pay_period("1", "05/31/2026", "06/20/2026", "06/30/2026")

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

    def test_a_comma_in_a_pay_rate_is_only_for_thousands(self):
        for typed in ("9,50", "19,12", "$9,50", "1,00", "19.12,", ",50", "1,0000", "10,00.50"):
            with self.subTest(typed=typed):
                with self.assertRaises(ValidationError) as caught:
                    parse_pay_rate(typed)
                self.assertEqual(
                    str(caught.exception), "Pay rate needs a period before the cents, such as 19.12.")
        self.assertEqual(parse_pay_rate("0,019.12"), "19.12")
        for typed in ("1,000", "$1,234.50", "1,000,000"):
            with self.subTest(typed=typed), self.assertRaisesRegex(ValidationError, "more than \\$999"):
                parse_pay_rate(typed)
        with self.assertRaisesRegex(ValidationError, "dollar amount"):
            parse_pay_rate("nine,fifty")

    def change(self, name="Shawn Evans", **changes):
        """Save Shawn with everything different, except for ``changes``."""
        values = {
            "new_name": "Shawn King", "schedule": [[("9am", "5PM")], *weekly_schedule()[1:]],
            "emplid": "90000005", "pay_rate": "25.5", "department": " Bio  Lab ",
            "dept_number": "700-60", "extension": "1234", **changes,
        }
        self.db.update_employee(name, **values)

    def test_update_employee_saves_everything_together(self):
        schedule = weekly_schedule()
        schedule[4] = [("12PM", "2PM"), ("2:15PM", "3:15PM")]
        self.db.create_employee("Shawn Evans", schedule, "90000001")
        self.db.create_employee("Ada Lovelace", schedule, "90000002")
        ada = self.db.list_employees()[1]
        self.change("shawn evans")
        week = ((("9AM", "5PM"),), *[()] * 6)
        self.assertEqual(self.db.list_employees(), [
            Employee("Shawn King", "90000005", week, "25.50", "Bio Lab", "700-60", "1234", "King"), ada])

    def names(self, db=None):
        return [(e.name, e.first, e.last) for e in (db or self.db).list_employees()]

    def test_a_last_name_can_have_more_than_one_word(self):
        self.db.create_employee("Maria Garcia Lopez", weekly_schedule(), "1", last="Garcia  Lopez")
        self.db.create_employee("Mary Ann Smith", weekly_schedule(), "2")  # nobody said which part
        garcia, smith = self.names()
        self.assertEqual(garcia, ("Maria Garcia Lopez", "Maria", "Garcia Lopez"))
        self.assertEqual(smith, ("Mary Ann Smith", "Mary Ann", "Smith"))
        self.db.ensure_schema()
        self.db.set_employee_emplid("Maria Garcia Lopez", "3")
        self.assertEqual(self.names()[0], garcia)

        self.db.rename_employee("mary ann smith", "Mary  Ann Van Buren", "Van Buren")
        self.change("maria garcia lopez", new_name="Maria de la Cruz", last="de la Cruz")
        self.assertEqual(self.names(), [
            ("Maria de la Cruz", "Maria", "de la Cruz"), ("Mary Ann Van Buren", "Mary Ann", "Van Buren")])
        with self.assertRaises(ValidationError):
            self.db.rename_employee("Maria de la Cruz", "Maria Cruz", "de la Cruz")
        self.assertEqual(len(self.names()), 2)

    def test_names_from_version_1_8_get_the_split_they_printed_with(self):
        path = str(Path(self.tmp.name) / "version_1_8.db")
        con = sqlite3.connect(path)
        con.executescript("""
            CREATE TABLE employees(
                employee_id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE, emplid TEXT UNIQUE,
                pay_rate TEXT NOT NULL DEFAULT '19.12', department TEXT NOT NULL DEFAULT 'Learning Center',
                dept_number TEXT NOT NULL DEFAULT '885-54', extension TEXT NOT NULL DEFAULT '5821');
            INSERT INTO employees(name) VALUES('Maria Garcia Lopez'), ('Ada Lovelace'), ('Cher');
        """)
        con.close()
        old = SocksDatabase(path)
        for _ in range(2):  # Running the migration again changes nothing.
            old.ensure_schema()
            self.assertEqual(self.names(old), [
                ("Maria Garcia Lopez", "Maria Garcia", "Lopez"), ("Ada Lovelace", "Ada", "Lovelace"),
                ("Cher", "", "Cher")])
        old.rename_employee("Maria Garcia Lopez", "Maria Garcia Lopez", "Garcia Lopez")
        old.ensure_schema()
        self.assertEqual(self.names(old)[0], ("Maria Garcia Lopez", "Maria", "Garcia Lopez"))
        # A copy that is still on 1.8 can share this database, and only knows the whole name.
        with old.connection() as con:
            con.execute("UPDATE employees SET name='Maria Rossi' WHERE name='Maria Garcia Lopez'")
            con.execute("INSERT INTO employees(name) VALUES('Bo Test')")
        self.assertEqual(
            [self.names(old)[n] for n in (0, 3)], [("Maria Rossi", "Maria", "Rossi"), ("Bo Test", "Bo", "Test")])

    def test_update_employee_changes_nothing_when_any_part_is_refused(self):
        schedule = weekly_schedule()
        schedule[4] = [("12PM", "2PM"), ("2:15PM", "3:15PM")]
        self.db.create_employee("Shawn Evans", schedule, "90000001")
        self.db.create_employee("Ada Lovelace", weekly_schedule(), "90000002")
        before = self.db.list_employees()
        bad_week = [*weekly_schedule()[:6], [("5PM", "9AM")]]
        for changes, error, message in (
            ({"new_name": "ADA lovelace"}, DuplicateError, "ADA lovelace already exists."),
            ({"emplid": "90000002"}, DuplicateError,
             "EMPLID 90000002 is already assigned to another employee."),
            ({"new_name": " "}, ValidationError, "Employee name cannot be empty."),
            ({"emplid": ""}, ValidationError, "EMPLID is required"),
            ({"pay_rate": "9,50"}, ValidationError, "Pay rate"),
            ({"department": ""}, ValidationError, "Type the department."),
            ({"dept_number": "x"}, ValidationError, "Dept number"),
            ({"extension": "x"}, ValidationError, "Extension"),
            ({"schedule": bad_week}, ValidationError, "Saturday: End time 9 AM"),
            ({"schedule": []}, ValidationError, "seven weekdays"),
            ({"name": "Nobody"}, NotFoundError, "Employee 'Nobody' does not exist."),
        ):
            with self.subTest(changes=changes):
                with self.assertRaises(error) as caught:
                    self.change(**changes)
                self.assertIn(message, str(caught.exception))
                self.assertEqual(self.db.list_employees(), before)

        # Stopping at the very last step undoes the ones before it.
        with patch.object(SocksDatabase, "_add_shifts", side_effect=sqlite3.OperationalError):
            with self.assertRaises(sqlite3.OperationalError):
                self.change()
        self.assertEqual(self.db.list_employees(), before)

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

    def test_a_day_is_rounded_once_after_adding_its_minutes(self):
        self.assertEqual(day_hours([("12PM", "2:10PM"), ("2:20PM", "3:30PM")]), 3.33)
        self.assertEqual(day_hours([("1PM", "4PM")]), 3)
        self.assertEqual(day_hours([]), 0)
        for minutes in range(1, 24 * 60):
            # What toHours in frontend/src/time.ts gives: Math.round(minutes / 0.6) / 100.
            shown = math.floor(minutes / 0.6 + 0.5) / 100
            self.assertEqual(day_hours([("12AM", _stored(minutes))]), shown, minutes)

    def test_hours_add_up_without_stray_digits(self):
        for hundredths in range(1, 2400, 7):
            for days in range(1, 8):
                self.assertEqual(add_hours([hundredths / 100] * days), hundredths * days / 100)
        self.assertEqual(add_hours([]), 0)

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
