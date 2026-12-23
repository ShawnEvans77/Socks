import sqlite3
import tempfile
import unittest
from pathlib import Path

from src.objects.pay_table import PayTable
from src.utils.database import (
    DuplicateError,
    NotFoundError,
    SocksDatabase,
    ValidationError,
    create_from_starter,
    parse_date,
    parse_pay_period,
    parse_year,
)

class DatabaseTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / "socks.db")
        self.db = SocksDatabase(self.path)
        self.db.ensure_schema()

    def tearDown(self):
        self.tmp.cleanup()

    def test_create_from_starter_copies_only_when_missing(self):
        starter = SocksDatabase(str(Path(self.tmp.name) / "starter.db"))
        starter.ensure_schema()
        starter.create_pay_period("1", "04/05/2026", "04/20/2026", "04/30/2026")
        fresh = Path(self.tmp.name) / "new" / "socks.db"

        self.assertTrue(create_from_starter(fresh, starter.path))
        self.assertEqual(SocksDatabase(str(fresh)).list_pay_periods(), starter.list_pay_periods())

        # An existing database is never overwritten.
        self.db.create_pay_period("2", "04/19/2026", "05/04/2026", "05/28/2026")
        self.assertFalse(create_from_starter(self.path, starter.path))
        self.assertEqual([p.pay_period for p in self.db.list_pay_periods()], ["2"])

        # A missing starter is not an error, and nothing is created.
        missing = Path(self.tmp.name) / "other.db"
        self.assertFalse(create_from_starter(missing, Path(self.tmp.name) / "nope.db"))
        self.assertFalse(missing.exists())

    def test_shipped_starter_has_calendar_but_no_people(self):
        shipped = Path(__file__).resolve().parent.parent / "resources" / "database" / "starter.db"
        con = sqlite3.connect(f"file:{shipped}?mode=ro", uri=True)
        try:
            count = lambda table: con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            self.assertGreater(count("payroll_schedule"), 0)
            self.assertGreater(count("days_off"), 0)
            self.assertEqual(count("employees"), 0)
            self.assertEqual(count("employee_schedule_segments"), 0)
        finally:
            con.close()

    def test_date_period_and_year_validation(self):
        self.assertEqual(parse_date("1/2/2026"), "01/02/2026")
        self.assertEqual(parse_pay_period("26"), "26")
        self.assertEqual(parse_year("2027"), "2027")

        with self.assertRaises(ValidationError):
            parse_date("02/31/2026")
        with self.assertRaises(ValidationError):
            parse_pay_period("27")
        with self.assertRaises(ValidationError):
            parse_pay_period("²")  # isnumeric() but not a valid int()
        with self.assertRaises(ValidationError):
            parse_year("1899")

    def test_schema_dedupes_and_adds_unique_constraints(self):
        con = sqlite3.connect(self.path)
        try:
            cur = con.cursor()
            cur.execute("DROP TABLE payroll_schedule")
            cur.execute("DROP TABLE days_off")
            cur.execute("CREATE TABLE payroll_schedule(pay_period TEXT, start_date TEXT, end_date TEXT)")
            cur.execute("CREATE TABLE days_off(invalid_dates TEXT)")
            cur.executemany(
                "INSERT INTO payroll_schedule(pay_period,start_date,end_date) VALUES(?,?,?)",
                [
                    ("1", "2026-01-01", "2026-01-14"),
                    ("1", "01/15/2026", "01/28/2026"),
                ],
            )
            cur.executemany(
                "INSERT INTO days_off(invalid_dates) VALUES(?)",
                [("02/12/2026",), ("02/12/2026",)],
            )
            con.commit()
        finally:
            con.close()

        self.db.ensure_schema()

        self.assertEqual(len(self.db.list_pay_periods()), 1)
        self.assertEqual(self.db.list_invalid_dates(), ["02/12/2026"])

        with self.assertRaises(sqlite3.IntegrityError):
            con = sqlite3.connect(self.path)
            try:
                con.execute(
                    "INSERT INTO days_off(invalid_dates) VALUES(?)",
                    ("02/12/2026",),
                )
            finally:
                con.close()

    def test_pay_period_create_update_delete(self):
        period = self.db.create_pay_period("1", "01/04/2026", "01/16/2026", "01/30/2026")

        self.assertEqual(period.start_date, "01/04/2026")
        self.assertEqual(period.end_date, "01/17/2026")
        self.assertEqual(period.due_date, "01/16/2026")
        self.assertEqual(period.pay_date, "01/30/2026")

        with self.assertRaises(DuplicateError):
            self.db.create_pay_period("1", "01/18/2026", "01/30/2026", "02/13/2026")

        updated = self.db.update_pay_period("1", "01/18/2026", "01/30/2026", "02/13/2026")
        self.assertEqual(updated.end_date, "01/31/2026")
        self.assertEqual(updated.due_date, "01/30/2026")
        self.assertEqual(updated.pay_date, "02/13/2026")

        self.db.delete_pay_period("1")
        self.assertEqual(self.db.list_pay_periods(), [])

        with self.assertRaises(NotFoundError):
            self.db.delete_pay_period("1")

    def test_new_and_changed_pay_periods_start_on_a_sunday(self):
        self.db.create_pay_period("1", "01/04/2026", "01/19/2026", "01/29/2026")
        saved = self.db.list_pay_periods()
        for start in ("01/05/2026", "01/10/2026", "01/17/2026"):
            for change in (self.db.create_pay_period, self.db.update_pay_period):
                with self.subTest(start=start, change=change.__name__):
                    with self.assertRaises(ValidationError) as caught:
                        change("2" if change == self.db.create_pay_period else "1",
                               start, "02/02/2026", "02/12/2026")
                    self.assertEqual(str(caught.exception), "Start date must be a Sunday.")
        self.assertEqual(self.db.list_pay_periods(), saved)

    def test_saved_periods_on_other_weekdays_still_work(self):
        con = sqlite3.connect(self.path)
        try:
            con.executescript("""
                DROP TABLE payroll_schedule;
                CREATE TABLE payroll_schedule(pay_period TEXT, start_date TEXT, end_date TEXT);
                INSERT INTO payroll_schedule VALUES('3', '2026-01-08', '2026-01-21');
            """)
        finally:
            con.close()
        self.db.ensure_schema()
        thursday = self.db.list_pay_periods()
        self.assertEqual([p.start_date for p in thursday], ["01/08/2026"])
        self.assertEqual(PayTable(self.db).start_date_string(3), "01/08/26")

        other = SocksDatabase(str(Path(self.tmp.name) / "other.db"))
        other.ensure_schema()
        self.assertEqual(other.missing_pay_periods(thursday), thursday)
        self.assertEqual(other.restore_pay_periods(thursday), thursday)
        self.assertEqual(other.list_pay_periods(), thursday)

    def test_invalid_date_create_update_delete(self):
        self.assertEqual(self.db.create_invalid_date("2/12/2026"), "02/12/2026")

        with self.assertRaises(DuplicateError):
            self.db.create_invalid_date("02/12/2026")

        self.assertEqual(
            self.db.update_invalid_date("02/12/2026", "02/13/2026"),
            "02/13/2026",
        )
        self.db.delete_invalid_date("02/13/2026")
        self.assertEqual(self.db.list_invalid_dates(), [])

    def test_delete_invalid_dates_by_year(self):
        for date in ("01/01/2026", "02/01/2026", "01/01/2027"):
            self.db.create_invalid_date(date)

        self.assertEqual(self.db.count_invalid_dates_in_year("2026"), 2)
        self.assertEqual(self.db.delete_invalid_dates_in_year("2026"), 2)
        self.assertEqual(self.db.list_invalid_dates(), ["01/01/2027"])

    def test_delete_pay_periods_by_year_requires_start_and_end_in_year(self):
        con = sqlite3.connect(self.path)
        try:
            con.executemany(
                "INSERT INTO payroll_schedule(pay_period,start_date,end_date) VALUES(?,?,?)",
                [
                    ("1", "12/20/2025", "01/02/2026"),
                    ("2", "01/03/2026", "01/16/2026"),
                    ("3", "12/20/2026", "01/02/2027"),
                ],
            )
            con.commit()
        finally:
            con.close()

        self.assertEqual(self.db.count_pay_periods_in_year("2026"), 1)
        self.assertEqual(self.db.delete_pay_periods_in_year("2026"), 1)
        self.assertEqual([row.pay_period for row in self.db.list_pay_periods()], ["1", "3"])


if __name__ == "__main__":
    unittest.main()
