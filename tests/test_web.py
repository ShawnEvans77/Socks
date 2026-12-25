import datetime as dt
import sqlite3
import tempfile
import unittest
from contextlib import closing
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from tests.support import SocksDatabase, ValidationError

from pypdf import PdfReader

from src.constants import filenames
from src.utils.database import parse_time
from src.constants.schedule import weekday_index
from src import calendar_view, services
from web.app import DIST, create_app

TEMPLATE_PDF = Path(filenames.asset_folder) / filenames.pdf_input_folder / filenames.starting_pdf
# 04/05/2026 is a Sunday.
PERIOD_START = "04/05/2026"
PERIOD = "2026-04-05"


def this_sunday():
    """The start of a pay period that has today in it."""
    today = dt.date.today()
    return today - dt.timedelta(days=weekday_index(today))


def dates(start, *others):
    """Dates the way the database takes them: ``start``, then days after it."""
    return [
        (start + dt.timedelta(days=days)).strftime("%m/%d/%Y") for days in (0, *others)
    ]


def weekly(**days):
    order = ("sun", "mon", "tue", "wed", "thu", "fri", "sat")
    return [days.get(day, []) for day in order]


class ServiceTests(unittest.TestCase):
    def test_shown_times_round_trip_to_the_stored_format(self):
        for stored in ("9AM", "12PM", "2:15PM", "12AM", "11:59PM"):
            self.assertEqual(parse_time(services.shift_fields([(stored, stored)])[0]), stored)
        self.assertEqual(services.shift_fields([("9AM", "5PM")]), ["9 AM", "5 PM", "", ""])
        self.assertEqual(services.shift_fields([]), ["", "", "", ""])

    def test_browser_dates_convert_to_the_stored_format(self):
        self.assertEqual(services.date_from_input("2026-11-13"), "11/13/2026")
        self.assertEqual(services.date_from_input("11/13/2026"), "11/13/2026")
        for bad in ("", "2026-02-30", "tomorrow"):
            with self.assertRaises(ValidationError):
                services.date_from_input(bad)

    def test_intervals_validate_pairs_and_order(self):
        self.assertEqual(services.parse_intervals("", "", "", ""), ())
        self.assertEqual(
            services.parse_intervals("12 PM", "2 PM", "2:15 PM", "3:15 PM"),
            (("12PM", "2PM"), ("2:15PM", "3:15PM")),
        )
        for bad in (
            ("9 AM", "", "", ""),
            ("10 AM", "9 AM", "", ""),
            ("9 AM", "12 PM", "11 AM", "1 PM"),
        ):
            with self.assertRaises(ValidationError):
                services.parse_intervals(*bad)

    def test_hours_are_written_the_way_people_say_them(self):
        self.assertEqual(
            services.format_shifts([("12PM", "2PM"), ("2:15PM", "5:15PM")]),
            "12 PM to 2 PM, 2:15 PM to 5:15 PM",
        )
        self.assertEqual(services.format_shifts([]), "")

    def test_minutes_leave_out_a_stored_shift_that_cannot_be_read(self):
        self.assertEqual(services.shift_minutes([("7AM", "10AM"), ("5:30PM", "10PM")]), 450)
        self.assertEqual(services.shift_minutes([("soon", "9AM"), ("5PM", "9AM")]), 0)

    def test_lists_are_joined_the_way_people_say_them(self):
        self.assertEqual(services.join_days([]), "")
        self.assertEqual(services.join_days(["Mon"]), "Mon")
        self.assertEqual(services.join_days(["Mon", "Tue", "Wed"]), "Mon, Tue and Wed")

    def test_current_pay_period_includes_last_day(self):
        class Table:
            @staticmethod
            def get_pay_dict():
                return {"2026-11-01": (dt.datetime(2026, 11, 1), dt.datetime(2026, 11, 14))}

        self.assertEqual(services.current_pay_period(Table, dt.date(2026, 11, 14)), "2026-11-01")
        self.assertEqual(services.current_pay_period(Table, dt.date(2026, 11, 1)), "2026-11-01")
        self.assertIsNone(services.current_pay_period(Table, dt.date(2026, 11, 15)))

    def test_timesheets_are_named_after_the_person_and_the_year(self):
        for start, name in (
            (dt.date(2026, 11, 1), "Shawn_Evans_Timesheet_19_2026.pdf"),
            # The same number can start twice in 2034, so the second has its date.
            (dt.date(2034, 1, 1), "Shawn_Evans_Timesheet_19_2034.pdf"),
            (dt.date(2034, 12, 31), "Shawn_Evans_Timesheet_19_2034-12-31.pdf"),
        ):
            self.assertEqual(services.timesheet_file_name("Shawn_Evans", 19, start), name)


class WebAppTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="socks-web-tests-")
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.db_path = root / "socks.db"
        self.output = root / "timesheets"

        self.db = SocksDatabase(str(self.db_path))
        self.db.ensure_schema()
        self.db.create_pay_period("1", PERIOD_START, "04/20/2026", "04/30/2026")
        self.db.create_invalid_date("04/08/2026")  # Wednesday of week one
        self.db.create_employee(
            "Shawn Evans",
            weekly(
                mon=[("1PM", "4PM")],
                wed=[("12PM", "3PM")],
                thu=[("12PM", "2PM"), ("2:15PM", "3:15PM")],
            ),
            "90000001",
        )

        # Tests never read the real backup; each one builds its own when needed.
        self.backup_path = root / "starter.db"
        app = create_app(self.db_path, TEMPLATE_PDF, self.output, self.backup_path)
        self.client = app.test_client()

    def get(self, url, status=200):
        response = self.client.get(url)
        self.assertEqual(response.status_code, status, response.get_data(as_text=True))
        return response.get_json()

    def post(self, url, body, status=200):
        response = self.client.post(url, json=body)
        self.assertEqual(response.status_code, status, response.get_data(as_text=True))
        return response.get_json()

    def make(self, *answers, status=200, **fields):
        """Make a timesheet. Any answers mean something changed."""
        body = {
            "employee": "Shawn Evans", "period": PERIOD,
            "changes": "some" if answers else "none", "answers": list(answers), **fields,
        }
        return self.post("/api/timesheet", body, status)

    def pdf_text(self, name="Shawn_Evans_Timesheet_1_2026.pdf"):
        return PdfReader(BytesIO((self.output / name).read_bytes())).pages[0].extract_text()

    def employee(self, name="shawn evans"):
        return services.find_employee(self.db.list_employees(), name)

    # ── Safety ───────────────────────────────────────────────────────────────

    def test_other_sites_and_hosts_are_refused(self):
        delete = {"date": "2026-04-08"}
        for headers in (
            {"Host": "evil.example"},
            {"Origin": "http://evil.example"},
            {"Origin": "http://localhost:9999"},
            {"Origin": "null"},
        ):
            with self.subTest(headers=headers):
                response = self.client.post("/api/days-off/delete", json=delete, headers=headers)
                self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.get("/api/home", headers={"Host": "evil.example"}).status_code, 403)
        self.assertEqual(self.db.list_invalid_dates(), ["04/08/2026"])

        for host in ("127.0.0.1:5050", "localhost:5050", "[::1]:5050"):
            with self.subTest(host=host):
                self.assertEqual(
                    self.client.get("/api/home", headers={"Host": host}).status_code, 200)
        response = self.client.post(
            "/api/days-off/delete", json=delete,
            headers={"Host": "localhost:5050", "Origin": "http://localhost:5050"})
        self.assertEqual(response.status_code, 200)

    def test_no_other_site_can_show_socks_in_a_frame(self):
        for url in ("/", "/api/home", "/nope", "/api/nope"):
            with self.subTest(url=url), self.client.get(url) as response:
                self.assertEqual(response.headers["Content-Security-Policy"], "frame-ancestors 'none'")
                self.assertEqual(response.headers["X-Frame-Options"], "DENY")

    def test_a_plain_form_from_anywhere_changes_nothing(self):
        # A web form can't send JSON, so nothing but this app's own code gets through.
        for data in ({"date": "2026-04-08"}, b'{"date": "2026-04-08"}', b"[]", b"nope"):
            with self.subTest(data=data):
                self.assertEqual(
                    self.client.post("/api/days-off/delete", data=data).status_code, 400)
        self.assertEqual(self.client.post("/api/days-off/delete", json=["x"]).status_code, 400)
        self.assertEqual(self.db.list_invalid_dates(), ["04/08/2026"])

    def test_files_cannot_escape_their_folders(self):
        self.output.mkdir()
        for name in ("../socks.db", "..%2Fsocks.db", "..%5Csocks.db", "%2e%2e/socks.db"):
            for folder in ("timesheets", "assets"):
                with self.subTest(name=name, folder=folder):
                    with self.client.get(f"/{folder}/{name}") as response:
                        self.assertNotIn(b"SQLite format", response.get_data())

    def test_delete_only_reaches_listed_timesheets(self):
        self.make()
        for name in ("../socks.db", "..\\socks.db", str(self.db_path), "", None, 3, ["x"]):
            with self.subTest(name=name):
                self.post("/api/timesheets/delete", {"file": name}, 404)
        self.assertTrue(self.db_path.exists())
        self.post("/api/timesheets/delete", {"file": "Shawn_Evans_Timesheet_1_2026.pdf"})
        self.assertFalse((self.output / "Shawn_Evans_Timesheet_1_2026.pdf").exists())

    def test_built_files_are_sent_with_the_right_type(self):
        # Windows can have .js registered as plain text, and then the page stays blank.
        types = {".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2", ".webp": "image/webp"}
        with patch("mimetypes.guess_type", return_value=("text/plain", None)):
            for path in (DIST / "assets").iterdir():
                if path.suffix in types:
                    with self.client.get(f"/assets/{path.name}") as response:
                        self.assertEqual(response.mimetype, types[path.suffix])

    def test_every_page_address_serves_the_built_app(self):
        for url in ("/", "/start", "/timesheets", "/employees", "/timesheet?employee=Shawn+Evans", "/nope"):
            with self.subTest(url=url), self.client.get(url) as response:
                self.assertEqual(response.status_code, 200)
                self.assertIn('<div id="root">', response.get_data(as_text=True))
                self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.get("/api/nope", 404)

    # ── Home ─────────────────────────────────────────────────────────────────

    def test_home_shows_the_period_and_everyone(self):
        today = dt.date.today()
        start, due = this_sunday(), today + dt.timedelta(days=12)
        self.db.create_pay_period(
            "2", *(day.strftime("%m/%d/%Y") for day in (start, due, due + dt.timedelta(days=10))))
        self.db.create_employee("Ada Lovelace", weekly(tue=[("9AM", "11AM")]), None)
        home = self.get("/api/home")
        self.assertEqual((home["current"], home["period"]["number"]), (start.isoformat(), 2))
        self.assertEqual(home["period"]["daysLeft"], 12)
        people = {person["name"]: person for person in home["employees"]}
        self.assertEqual(people["Shawn Evans"]["emplid"], "90000001")
        self.assertEqual(people["Shawn Evans"]["hours"], 9)
        self.assertEqual(people["Ada Lovelace"]["emplid"], "")
        self.assertEqual(people["Ada Lovelace"]["schedule"][2], ["9 AM", "11 AM", "", ""])

    def test_home_points_to_the_last_period_while_it_is_still_due(self):
        today = dt.date.today()
        text = lambda days: (today + dt.timedelta(days=days)).strftime("%m/%d/%Y")
        last_start, start = this_sunday() - dt.timedelta(days=14), this_sunday()
        self.db.create_pay_period("2", *dates(last_start), text(1), text(11))
        self.db.create_pay_period("3", *dates(start), text(15), text(25))
        home = self.get("/api/home")
        self.assertEqual((home["stillDue"]["number"], home["stillDue"]["daysLeft"]), (2, 1))
        chosen = self.get(f"/api/home?period={last_start}")
        self.assertEqual((chosen["period"]["number"], chosen["current"]), (2, start.isoformat()))
        self.assertIsNone(chosen["stillDue"])

    def test_other_pdfs_have_no_owner(self):
        made = self.make()["file"]
        (self.output / "Evans_Timesheet_1.pdf").write_bytes(b"%PDF")
        owners = {s["file"]: s["owner"] for s in self.get("/api/timesheets")["timesheets"]}
        self.assertEqual(owners, {made: "Shawn Evans", "Evans_Timesheet_1.pdf": ""})

    def test_people_who_share_a_last_name_keep_their_own_timesheets(self):
        self.db.create_employee("Dana Evans", weekly(mon=[("9AM", "11AM")]), "90000009")
        self.assertNotEqual(self.make()["file"], self.make(employee="Dana Evans")["file"])
        self.assertEqual(len(list(self.output.iterdir())), 2)

    def test_saved_timesheets_are_listed_by_pay_period(self):
        for number, days in (("2", -14), ("3", 0)):
            start = this_sunday() + dt.timedelta(days=days)
            self.db.create_pay_period(number, *dates(start, 15, 25))
            self.make(period=start.isoformat())
        (self.output / "notes.pdf").write_bytes(b"%PDF")
        listed = self.get("/api/timesheets")["timesheets"]
        self.assertEqual([sheet["number"] for sheet in listed], [3, 2, None])
        self.assertEqual(
            [sheet["start"] for sheet in listed],
            [start.isoformat(), (start - dt.timedelta(days=14)).isoformat(), None])

    def test_the_same_number_in_two_years_makes_two_timesheets(self):
        self.db.create_pay_period("1", "04/04/2027", "04/19/2027", "05/13/2027")
        for start in ("2026-04-05", "2027-04-04"):
            self.assertEqual(self.make(period=start)["period"]["start"], start)
        listed = self.get("/api/timesheets")["timesheets"]
        self.assertEqual([(s["file"], s["owner"], s["number"], s["start"]) for s in listed], [
            ("Shawn_Evans_Timesheet_1_2027.pdf", "Shawn Evans", 1, "2027-04-04"),
            ("Shawn_Evans_Timesheet_1_2026.pdf", "Shawn Evans", 1, "2026-04-05")])
        self.make(status=404, period="1")

    def test_the_employees_page_and_the_timesheet_round_hours_the_same(self):
        shift = [("9AM", "12:20PM")]
        self.db.create_employee("Ann Lee", weekly(mon=shift, tue=shift, thu=shift, fri=shift, sat=shift), "93")
        people = {p["name"]: p["hours"] for p in self.get("/api/employees")["employees"]}
        self.assertEqual(people["Ann Lee"], 16.65)
        self.assertEqual(self.make(employee="Ann Lee")["weeks"][0], 16.65)

    def test_names_that_differ_only_in_punctuation_keep_their_own_timesheets(self):
        for name, emplid in (("Mary O'Brien", "91"), ("Mary OBrien", "92")):
            self.db.create_employee(name, weekly(mon=[("9AM", "5PM")]), emplid)
        self.assertEqual(self.make(employee="Mary O'Brien")["file"], "Mary_OBrien_Timesheet_1_2026.pdf")
        second = self.make(employee="Mary OBrien")["file"]
        self.assertEqual(second, "Mary_OBrien_2_Timesheet_1_2026.pdf")
        self.assertIn("91", self.pdf_text("Mary_OBrien_Timesheet_1_2026.pdf"))
        self.assertIn("92", self.pdf_text(second))
        owners = {s["file"]: s["owner"] for s in self.get("/api/timesheets")["timesheets"]}
        self.assertEqual(owners, {"Mary_OBrien_Timesheet_1_2026.pdf": "Mary O'Brien", second: "Mary OBrien"})
        # Even once the other one is gone, or their own name changes back and forth.
        self.post("/api/employees/delete", {"name": "Mary O'Brien"})
        self.assertEqual(self.make(employee="Mary OBrien")["file"], second)
        self.db.rename_employee("Mary OBrien", "Mary O'brien")
        self.assertEqual(self.make(employee="Mary O'brien")["file"], second)
        self.assertIn("91", self.pdf_text("Mary_OBrien_Timesheet_1_2026.pdf"))
        self.db.rename_employee("Mary O'brien", "Mary Smith")
        self.assertEqual(self.make(employee="Mary Smith")["file"], "Mary_Smith_Timesheet_1_2026.pdf")

    def test_a_new_person_never_replaces_the_timesheets_of_someone_renamed_or_deleted(self):
        page = {"payRate": "20", "department": "Math", "deptNumber": "7-1", "extension": "42",
                "schedule": [["9 AM", "5 PM", "", ""]] * 7}
        ann, first = {**page, "first": "Ann", "last": "Lee"}, "Ann_Lee_Timesheet_1_2026.pdf"
        self.post("/api/employees/add", {**ann, "emplid": "91"})
        self.assertEqual(self.make(employee="Ann Lee")["file"], first)
        self.post("/api/employees/edit", {**ann, "name": "Ann Lee", "last": "Smith", "emplid": "91"})
        self.post("/api/employees/add", {**ann, "emplid": "92"})
        second = self.make(employee="Ann Lee")["file"]
        self.assertEqual(second, "Ann_Lee_2_Timesheet_1_2026.pdf")
        self.post("/api/employees/delete", {"name": "Ann Lee"})
        # Someone renamed to it doesn't get it either.
        self.post("/api/employees/add", {**page, "first": "Bo", "last": "Test", "emplid": "93"})
        self.post("/api/employees/edit", {**ann, "name": "Bo Test", "emplid": "93"})
        self.assertEqual(self.make(employee="Ann Lee")["file"], "Ann_Lee_3_Timesheet_1_2026.pdf")
        self.assertIn("91", self.pdf_text(first))
        self.assertIn("92", self.pdf_text(second))
        owners = {s["file"]: s["owner"] for s in self.get("/api/timesheets")["timesheets"]}
        self.assertEqual((owners[first], owners[second]), ("", ""))

    def test_upgrading_keeps_the_file_names_of_people_with_timesheets(self):
        self.make()
        with closing(sqlite3.connect(self.db.path)) as con, con:
            con.execute("ALTER TABLE employees DROP COLUMN file_name")
        self.db.ensure_schema()
        self.assertEqual(self.db.list_employees()[0].file_name, "Shawn_Evans")

    def test_details_saved_before_there_were_limits_can_stay(self):
        with sqlite3.connect(self.db.path) as con:
            con.execute("UPDATE employees SET department=?, name=?, last_name='Evans'", ("D" * 50, "S" * 35 + " Evans"))
        con.close()
        person = self.get("/api/employees")["employees"][0]
        body = {**person, "last": "Smith", "payRate": "21"}
        self.post("/api/employees/edit", body)
        saved = self.db.list_employees()[0]
        self.assertEqual((saved.department, saved.last, saved.pay_rate), ("D" * 50, "Smith", "21.00"))
        body = {**body, "name": saved.name, "department": "E" * 41}
        self.assertIn("department", self.post("/api/employees/edit", body, 422)["errors"])

    def test_a_name_with_a_character_nobody_can_see_is_refused(self):
        body = {**self.get("/api/employees")["employees"][0], "first": "Sha\u0007wn"}
        self.assertIn("first", self.post("/api/employees/edit", body, 422)["errors"])

    def test_a_period_that_ends_in_2100_is_listed(self):
        self.db.create_pay_period("9", "12/27/2099", "12/28/2099", "12/31/2099")
        self.assertEqual(self.get("/api/pay-periods")["years"], ["2026"])

    # ── Timesheet ────────────────────────────────────────────────────────────

    def test_timesheet_describes_each_day(self):
        sheet = self.get(f"/api/timesheet?employee=shawn evans&period={PERIOD}")
        self.assertEqual(len(sheet["days"]), 14)
        sunday, monday, wednesday, thursday = (sheet["days"][n] for n in (0, 1, 3, 4))
        self.assertEqual((sunday["rest"], monday["rest"]), ("off", "worked"))
        self.assertEqual(monday["shifts"], [{"text": "1 PM to 4 PM", "minutes": 180}])
        # Nobody's hours on a closed day are guessed.
        self.assertEqual((wednesday["rest"], wednesday["shifts"]), ("closed", []))
        self.assertEqual(wednesday["times"], ["", "", "", ""])
        self.assertEqual([shift["minutes"] for shift in thursday["shifts"]], [120, 60])

    def test_the_pdf_prints_the_pay_period_the_chosen_way(self):
        both = {"dates": "1: 04/05/26 - 04/18/26", "number": "1"}
        self.assertEqual(self.get("/api/settings"), {"periodDates": True, "samples": both})
        self.make()
        self.assertIn(both["dates"], self.pdf_text())

        self.post("/api/settings", {"periodDates": False})
        self.assertFalse(self.get("/api/settings")["periodDates"])
        marks = [mark.get("text", "") for mark in self.make()["marks"]]
        self.assertNotIn("04/05/26", self.pdf_text())
        self.assertIn("1", marks)
        self.assertNotIn(both["dates"], marks)

        self.post("/api/settings", {"periodDates": "no"}, 400)
        # Updating Socks keeps the choice.
        self.db.ensure_schema()
        self.assertFalse(self.db.prints_period_dates())

    def test_timesheet_for_unknown_people_and_periods(self):
        self.get("/api/timesheet?employee=nobody", 404)
        self.assertIsNone(self.get("/api/timesheet?employee=Shawn Evans&period=2026-04-06")["period"])
        self.make(status=404, employee="Nobody")
        self.make(status=404, period="2026-04-06")
        self.make(status=400, changes="maybe")
        self.assertFalse(self.output.exists())

    def test_period_choices_are_every_period_newest_first(self):
        for number, start in (("25", -14), ("26", 0), ("2", 14), ("3", 28)):
            self.db.create_pay_period(
                number, *dates(this_sunday() + dt.timedelta(days=start), 15, 25))
        choices = self.get("/api/timesheet?employee=Shawn Evans")["choices"]
        self.assertEqual(
            [(c["number"], c["now"]) for c in choices],
            [(3, False), (2, False), (26, True), (25, False), (1, False)])
        for choice in choices:
            self.assertEqual(
                list(choice), ["number", "start", "range", "due", "daysLeft", "now"])
            self.assertRegex(choice["range"], r", \d{4} to .+, \d{4}$")
        for period in self.db.list_pay_periods():
            self.db.delete_pay_period(period.start_date)
        self.assertEqual(self.get("/api/timesheet?employee=Shawn Evans")["choices"], [])

    def test_normal_schedule_makes_pdf_with_expected_hours(self):
        # Week one loses Wednesday to the closed day: 3 + 3. Week two: 3 + 3 + 3.
        made = self.make()
        self.assertEqual((made["total"], made["weeks"]), (15, [6, 9]))
        self.assertNotIn("lines", made)
        self.assertEqual(made["file"], "Shawn_Evans_Timesheet_1_2026.pdf")
        text = self.pdf_text()
        for expected in ("90000001", "885-54", "Shawn Evans", "15"):
            self.assertIn(expected, text)
        with self.client.get("/timesheets/Shawn_Evans_Timesheet_1_2026.pdf?download=1") as response:
            self.assertEqual(response.mimetype, "application/pdf")
            self.assertIn("attachment", response.headers["Content-Disposition"])

    def test_totals_have_two_decimals_and_match_the_pdf(self):
        for weekday in range(4, 7):  # 5.67 three times is 17.009999999999998 to a computer
            self.db.set_employee_schedule("Shawn Evans", weekday, [("9AM", "2:40PM")])
        for weekday in (1, 3):
            self.db.set_employee_schedule("Shawn Evans", weekday, [])
        made = self.make()
        self.assertEqual((made["weeks"], made["total"]), ([17.01, 17.01], 34.02))
        drawn = [mark.get("text") for mark in made["marks"]]
        self.assertIn("17.01", drawn)
        self.assertIn("34.02", drawn)

    def test_no_means_no_even_with_answers_left_over(self):
        made = self.make(changes="none", answers=[{"day": 1, "kind": "missed"}])
        self.assertEqual(made["total"], 15)

    def test_missed_day_part_day_and_extra_day_change_hours(self):
        made = self.make(
            {"day": 1, "kind": "missed"},
            {"day": 4, "kind": "part", "skipped": [1]},
            {"day": 6, "kind": "custom", "times": ["9 AM", "1:30 PM", "", ""]},
        )
        # Week one: Thursday's first two hours, and 4.5 on Saturday.
        self.assertEqual((made["total"], made["weeks"]), (15.5, [6.5, 9]))
        self.assertIn("15.5", self.pdf_text())
        # The next timesheet starts clean: nothing is remembered between requests.
        self.assertEqual(self.make()["total"], 15)

    def test_missing_both_halves_of_a_split_day_is_a_missed_day(self):
        made = self.make({"day": 4, "kind": "part", "skipped": [0, 1]})
        self.assertEqual(made["total"], 12)

    def test_a_closed_day_can_still_be_worked(self):
        made = self.make({"day": 3, "kind": "custom", "times": ["10 AM", "12 PM", "", ""]})
        self.assertEqual(made["total"], 17)

    def test_unclear_answers_are_errors_and_never_guesses(self):
        missed = {"day": 1, "kind": "missed"}
        for answer, message in (
            ({"day": 1}, "Say what happened"),
            ({"day": 1, "kind": "maybe"}, "Say what happened"),
            ({"day": 0, "kind": "missed"}, "nothing to miss"),
            ({"day": 3, "kind": "missed"}, "nothing to miss"),
            ({"day": 1, "kind": "part", "skipped": [0]}, "Pick which shift"),
            ({"day": 4, "kind": "part", "skipped": []}, "Pick which shift"),
            ({"day": 4, "kind": "part", "skipped": [2]}, "Pick which shift"),
            ({"day": 4, "kind": "part", "skipped": [True]}, "Pick which shift"),
            ({"day": 1, "kind": "custom"}, "Enter the hours"),
            ({"day": 1, "kind": "custom", "times": ["", "", "", ""]}, "Enter the hours"),
            ({"day": 1, "kind": "custom", "times": ["9 AM", "", "", ""]}, "both a start"),
            ({"day": 1, "kind": "custom", "times": ["5 PM", "9 AM", "", ""]}, ""),
            ({"day": 1, "kind": "custom", "times": ["soon", "9 AM", "", ""]}, "Start time “soon” isn't a time. Times are written like 2 PM or 9:30 AM."),
            ({"day": 1, "kind": "custom", "times": [9, 10, "", ""]}, "Enter the hours"),
        ):
            with self.subTest(answer=answer):
                errors = self.make(answer, status=422)["dayErrors"]
                self.assertEqual(list(errors), [str(answer["day"])])
                self.assertIn(message, errors[str(answer["day"])])
        twice = self.make(missed, {**missed, "kind": "custom", "times": ["9 AM", "10 AM", "", ""]}, status=422)
        self.assertIn("two answers", twice["dayErrors"]["1"])
        for nonsense in ("x", None, [1], [{"day": 14, "kind": "missed"}], [{"day": "1"}], [{"day": True}]):
            with self.subTest(nonsense=nonsense):
                self.make(status=400, changes="some", answers=nonsense)
        self.assertFalse(self.output.exists())

    def test_pdf_uses_each_employees_own_pay_rate(self):
        self.db.set_employee_pay_rate("Shawn Evans", "21.50")
        self.make()
        self.assertIn("$21.50", self.pdf_text())

    def test_bad_saved_schedule_is_caught_when_making_a_timesheet(self):
        with closing(sqlite3.connect(self.db_path)) as con, con:
            con.execute("UPDATE employee_schedule_segments SET end_time='9AM' WHERE weekday=1")
        made = self.make(status=500)
        self.assertIn("Couldn't make the timesheet", made["error"])
        self.assertTrue(made["fixSchedule"])
        self.assertFalse(self.output.exists())

    def test_a_pdf_that_cannot_be_saved_says_so(self):
        (self.output / "Shawn_Evans_Timesheet_1_2026.pdf").mkdir(parents=True)
        self.assertIn("close it and try again", self.make(status=500)["error"])

    def test_missing_emplid_is_required_then_saved(self):
        self.db.create_employee("Ada Lovelace", weekly(tue=[("9AM", "11AM")]), None)
        for bad in ("", "12ab", "90000001"):  # the last one is Shawn's
            with self.subTest(bad=bad):
                self.assertTrue(
                    self.make(status=422, employee="Ada Lovelace", emplid=bad)["emplidError"])
        self.assertIsNone(self.employee("ada lovelace").emplid)
        self.make(employee="Ada Lovelace", emplid="90000002")
        self.assertEqual(self.employee("ada lovelace").emplid, "90000002")
        self.assertIn("90000002", self.pdf_text("Ada_Lovelace_Timesheet_1_2026.pdf"))
        self.assertEqual(self.employee("ada lovelace").last, "Lovelace")
        # A saved EMPLID is never replaced from this page.
        self.make(emplid="123")
        self.assertEqual(self.employee().emplid, "90000001")

    def test_an_emplid_can_be_corrected_until_the_timesheet_is_made(self):
        self.db.create_employee("Ada Lovelace", weekly(tue=[("9AM", "11AM")]), None)
        ada = {"employee": "Ada Lovelace"}
        with patch("web.app.write_over", side_effect=PermissionError):
            self.make(status=500, emplid="22222222", **ada)
        self.make({"day": 0, "kind": "missed"}, status=422, emplid="22222222", **ada)
        self.assertIsNone(self.employee("ada lovelace").emplid)
        self.make(emplid="33333333", **ada)
        self.assertEqual(self.employee("ada lovelace").emplid, "33333333")
        self.assertIn("33333333", self.pdf_text("Ada_Lovelace_Timesheet_1_2026.pdf"))

    def test_a_save_that_fails_leaves_the_last_timesheet_whole(self):
        real = Path.write_bytes

        def full(path, data):  # the disk has room for the last timesheet, not for this one
            real(path, data if data in before else data[:1000])
            if data not in before:
                raise OSError("disk full")

        before = []
        with patch.object(Path, "write_bytes", full):
            self.make(status=500)
        self.assertEqual(list(self.output.iterdir()), [])
        self.make()
        before = [(self.output / "Shawn_Evans_Timesheet_1_2026.pdf").read_bytes()]
        with patch.object(Path, "write_bytes", full):
            self.make({"day": 1, "kind": "missed"}, status=500)
        self.assertEqual([path.read_bytes() for path in self.output.iterdir()], before)

    def test_a_name_the_pdf_cannot_print_says_so(self):
        self.db.create_employee("محمد علي", weekly(mon=[("9AM", "5PM")]), "91")
        made = self.make(employee="محمد علي", status=500)
        self.assertIn("The PDF can't print “", made["error"])
        self.assertFalse(made.get("fixSchedule"))
        self.assertEqual(list(self.output.glob("*")), [])

    # ── Employees ────────────────────────────────────────────────────────────

    def person(self, **changes):
        return {
            "first": "Grace", "last": "Hopper", "emplid": "90000003", "payRate": "20",
            "department": "Math", "deptNumber": "700-12", "extension": "0042", "schedule": [["", "", "", ""] for _ in range(7)], **changes,
        }

    def test_create_employee_with_split_schedule(self):
        rows = [["", "", "", ""] for _ in range(7)]
        rows[2] = ["9 AM", "12 PM", "1 PM", "4 PM"]
        self.assertEqual(
            self.post("/api/employees/add", self.person(schedule=rows))["message"],
            "Grace Hopper added.")
        grace = self.employee("grace hopper")
        self.assertEqual((grace.emplid, grace.pay_rate), ("90000003", "20.00"))
        self.assertEqual((grace.department, grace.dept_number, grace.extension), ("Math", "700-12", "0042"))
        # The next person starts with the same department.
        self.assertEqual(self.get("/api/employees")["defaults"], {
            "payRate": "19.12", "department": "Math", "deptNumber": "700-12", "extension": "0042"})
        self.assertEqual([tuple(s) for s in grace.schedule[2]], [("9AM", "12PM"), ("1PM", "4PM")])

    def test_the_last_name_is_what_was_typed_in_its_box(self):
        self.post("/api/employees/add", self.person(first="Maria", last=" Garcia  Lopez "))
        names = lambda: [(p["name"], p["first"], p["last"]) for p in self.get("/api/employees")["employees"]][1:]
        self.assertEqual(names(), [("Maria Garcia Lopez", "Maria", "Garcia Lopez")])
        marks = [mark.get("text") for mark in self.make(employee="Maria Garcia Lopez")["marks"]]
        for expected in ("Garcia Lopez", "Maria", "Maria Garcia Lopez"):
            self.assertIn(expected, marks)

        # Someone saved by an earlier version is corrected without changing the whole name.
        body = self.person(name="Maria Garcia Lopez")
        self.post("/api/employees/edit", {**body, "first": "Maria Garcia", "last": "Lopez"})
        self.assertEqual(names(), [("Maria Garcia Lopez", "Maria Garcia", "Lopez")])
        self.post("/api/employees/edit", {**body, "first": "Maria", "last": "Garcia Lopez"})
        self.assertEqual(names(), [("Maria Garcia Lopez", "Maria", "Garcia Lopez")])

    def test_create_employee_rejects_bad_input(self):
        for change, field in (
            ({"first": ""}, "first"), ({"last": " "}, "last"),
            ({"first": "SHAWN", "last": "evans"}, "first"),
            ({"emplid": ""}, "emplid"), ({"emplid": "x1"}, "emplid"),
            ({"emplid": "90000001"}, "emplid"),
            ({"department": " "}, "department"), ({"deptNumber": "abc"}, "deptNumber"),
            ({"extension": ""}, "extension"), ({"payRate": "free"}, "payRate"), ({"payRate": "0"}, "payRate"),
            ({"payRate": "9,50"}, "payRate"),
        ):
            with self.subTest(change=change):
                errors = self.post("/api/employees/add", self.person(**change), 422)["errors"]
                self.assertEqual(list(errors), [field])
        rows = self.person()["schedule"]
        rows[1] = ["5 PM", "9 AM", "", ""]
        self.assertEqual(
            list(self.post("/api/employees/add", self.person(schedule=rows), 422)["dayErrors"]), ["1"])
        for rows in (None, [], [["", "", ""]] * 7, [[1, 2, 3, 4]] * 7):
            self.post("/api/employees/add", self.person(schedule=rows), 400)
        self.assertEqual(len(self.db.list_employees()), 1)

    def test_details_too_long_for_the_pdf_are_refused(self):
        for field, text, message in (
            ("first", "x" * 31, "The first name can't be longer than 30 letters."),
            ("last", "x" * 31, "The last name can't be longer than 30 letters."),
            ("emplid", "1" * 21, "EMPLID can't be longer than 20 digits."),
            ("department", "x" * 41, "The department can't be longer than 40 letters."),
            ("deptNumber", "1" * 16, "Dept number can't be longer than 15 digits."),
            ("extension", "1" * 16, "Extension can't be longer than 15 digits."),
        ):
            for url, who in (("add", {}), ("edit", {"name": "Shawn Evans"})):
                with self.subTest(field=field, url=url):
                    body = {**self.person(**{field: text}), **who}
                    errors = self.post(f"/api/employees/{url}", body, 422)["errors"]
                    self.assertEqual(errors, {field: message})
        self.assertEqual([employee.name for employee in self.db.list_employees()], ["Shawn Evans"])

    def test_the_longest_details_allowed_fit_on_the_pdf(self):
        # W is the widest letter, so any real name has room to spare. The small one keeps
        # the capitals as typed.
        first = last = "W" * 29 + "w"
        self.post("/api/employees/add", self.person(
            first=first, last=last, emplid="8" * 20, payRate="999",
            department="Department of Biology and Earth Sciences", deptNumber="8" * 15, extension="8" * 15))
        marks = self.make(employee=f"{first} {last}")["marks"]
        printed = {mark["text"]: mark for mark in marks if mark["kind"] == "text"}
        for text in (first, last, f"{first} {last}", "8" * 20, "8" * 15, "$999.00",
                     "Department of Biology and Earth Sciences"):
            self.assertIn(text, printed)

    def test_a_longer_name_saved_before_there_was_a_limit_can_stay(self):
        first = "Maria de los Angeles Guadalupe Esperanza"
        self.db.create_employee(f"{first} Lopez", weekly(), "90000009")
        body = {**self.person(first=first, last="Lopez", emplid="90000009"), "name": f"{first} Lopez"}
        self.post("/api/employees/edit", {**body, "payRate": "30"})
        self.assertEqual(self.employee(f"{first} Lopez".casefold()).pay_rate, "30.00")
        errors = self.post("/api/employees/edit", {**body, "first": f"{first} Ana"}, 422)["errors"]
        self.assertEqual(list(errors), ["first"])

    def test_a_saved_name_too_long_to_print_says_so_in_words(self):
        name = f"{'x' * 200} Evans"
        self.db.create_employee(name, weekly(), "90000009")
        error = self.make(employee=name, status=500)["error"]
        self.assertEqual(
            error, f"Couldn't make the timesheet. “X{'x' * 28}…” is too long to fit on the timesheet.")

    def test_edit_employee(self):
        rows = [services.shift_fields(day) for day in self.employee().schedule]
        rows[1], rows[5] = ["", "", "", ""], ["10 AM", "2 PM", "", ""]
        body = {"name": "Shawn Evans", "first": "Shawn", "last": "Evans", "emplid": "90000005",
                "payRate": "25.5", "department": "Biology", "deptNumber": "700-60", "extension": "1234", "schedule": rows}
        self.post("/api/employees/edit", body)
        shawn = self.employee()
        self.assertEqual((shawn.emplid, shawn.pay_rate), ("90000005", "25.50"))
        self.assertEqual((shawn.department, shawn.dept_number, shawn.extension), ("Biology", "700-60", "1234"))
        self.assertEqual((list(shawn.schedule[1]), [tuple(s) for s in shawn.schedule[5]]), ([], [("10AM", "2PM")]))

        errors = self.post("/api/employees/edit", {**body, "emplid": "", "deptNumber": "x"}, 422)["errors"]
        self.assertEqual(sorted(errors), ["deptNumber", "emplid"])
        self.post("/api/employees/edit", {**body, "name": "Nobody"}, 404)
        self.assertEqual(self.employee().emplid, "90000005")

    def test_an_edit_that_fails_saves_nothing_and_names_its_field(self):
        # Someone else can take the name or EMPLID between the checks and the save.
        before = self.db.list_employees()
        body = {**self.person(), "name": "Shawn Evans"}
        self.assertNotEqual(before, [])
        real_update = SocksDatabase.update_employee
        for other, field, message in (
            (("Grace Hopper", "90000008"), "first", "Grace Hopper already exists."),
            (("Ada Lovelace", "90000003"), "emplid",
             "EMPLID 90000003 is already assigned to another employee."),
        ):
            def taken_first(db, *args):
                db.create_employee(other[0], weekly(), other[1])
                real_update(db, *args)

            with self.subTest(field=field), \
                 patch.object(SocksDatabase, "update_employee", taken_first):
                errors = self.post("/api/employees/edit", body, 422)["errors"]
                self.assertEqual(errors, {field: message})
                self.assertEqual(self.db.list_employees()[:1], before)
                self.db.delete_employee(other[0])
        self.assertEqual(self.post("/api/employees/edit", body)["message"], "Saved.")
        self.assertEqual(self.employee("grace hopper").emplid, "90000003")

    def test_someone_without_an_emplid_can_still_be_edited(self):
        self.db.create_employee("Ada Lovelace", weekly(), None)
        self.post("/api/employees/edit", {
            **self.person(deptNumber="885-61", emplid=""), "name": "Ada Lovelace", "first": "Ada", "last": "Lovelace"})
        self.assertEqual(self.employee("ada lovelace").dept_number, "885-61")

    def test_rename_employee(self):
        self.db.create_employee("Ada Lovelace", weekly(mon=[("9AM", "11AM")]), "90000009")
        rows = [services.shift_fields(day) for day in self.employee("ada lovelace").schedule]
        body = self.person(name="Ada Lovelace", emplid="90000009", schedule=rows)
        for names, field in (
            ({"first": "shawn", "last": "EVANS"}, "first"), ({"first": ""}, "first"), ({"last": ""}, "last"),
        ):
            errors = self.post("/api/employees/edit", {**body, **names}, 422)["errors"]
            self.assertEqual(list(errors), [field])
        self.post("/api/employees/edit", {**body, "first": "ada", "last": "lovelace"})
        self.assertEqual(self.employee("Ada Lovelace").name, "ada lovelace")
        self.post("/api/employees/edit", {**body, "first": "Ada", "last": "King"})
        self.assertIsNone(self.employee("Ada Lovelace"))
        ada = self.employee("Ada King")
        self.assertEqual((ada.emplid, list(ada.schedule[1])), ("90000009", [("9AM", "11AM")]))

    def test_delete_employee(self):
        self.make()
        self.post("/api/employees/delete", {"name": "Nobody"}, 404)
        self.post("/api/employees/delete", {"name": "Shawn Evans"})
        self.assertEqual(self.db.list_employees(), [])
        self.assertTrue((self.output / "Shawn_Evans_Timesheet_1_2026.pdf").exists())
        with self.db.connection() as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM employee_schedule_segments").fetchone(), (0,))

    # ── Pay periods ──────────────────────────────────────────────────────────

    good_period = {"number": "2", "start": "2026-04-19", "due": "2026-05-04", "pay": "2026-05-14"}

    def test_pay_period_add_edit_delete(self):
        self.assertEqual(self.get("/api/pay-periods")["next"], self.good_period)
        self.post("/api/pay-periods/add", self.good_period)
        self.post("/api/pay-periods/edit", {**self.good_period, "period": "2026-04-19", "due": "2026-05-05"})
        rows = self.get("/api/pay-periods")["rows"]
        self.assertEqual([row["number"] for row in rows], ["1", "2"])
        self.assertEqual(rows[1]["values"], {"start": "2026-04-19", "due": "2026-05-05", "pay": "2026-05-14"})
        self.assertEqual(rows[1]["end"], "2026-05-02")
        self.assertEqual(
            self.post("/api/pay-periods/delete", {"period": "2026-04-19"})["message"], "Pay period 2 deleted.")
        for gone in ("2026-04-19", "2", ""):
            self.post("/api/pay-periods/delete", {"period": gone}, 400)
        self.assertEqual([p.pay_period for p in self.db.list_pay_periods()], ["1"])

    def test_pay_period_error_names_its_field(self):
        for key, value, message in (
            ("number", "1", "already exists"), ("number", "27", "numbered 1 to 26"),
            ("number", "", "numbered 1 to 26"), ("start", "", "required"),
            ("start", "2026-04-05", "overlaps pay period 1"), ("start", "2026-04-12", "overlaps pay period 1"), ("start", "2026-04-20", "must be a Sunday"),
            ("due", "", "required"),
            ("pay", "garbage", "Payday"),
        ):
            with self.subTest(key=key, value=value):
                problem = self.post("/api/pay-periods/add", {**self.good_period, key: value}, 422)
                self.assertEqual(problem["field"], key)
                self.assertIn(message, problem["error"])
        self.assertEqual(
            self.post("/api/pay-periods/edit", {"period": PERIOD}, 422)["field"], "start")
        self.assertEqual(
            self.post("/api/pay-periods/edit", {**self.good_period, "period": PERIOD, "start": "2026-04-11"}, 422),
            {"error": "Start date must be a Sunday.", "field": "start"})
        self.assertEqual(len(self.db.list_pay_periods()), 1)

    def test_pay_periods_are_numbered_1_to_26_everywhere(self):
        for number in ("0", "27", "99", "-1", "1.5", ""):
            with self.subTest(number=number):
                problem = self.post("/api/pay-periods/add", {**self.good_period, "number": number}, 422)
                self.assertEqual(problem["field"], "number")
                self.assertEqual(problem["error"], "Pay periods are numbered 1 to 26.")
        self.post("/api/pay-periods/add", {**self.good_period, "number": "02"})
        self.assertEqual([p.pay_period for p in self.db.list_pay_periods()], ["1", "2"])

    def test_pay_period_delete_year_needs_a_yes(self):
        self.db.create_pay_period("26", "12/27/2026", "01/11/2027", "02/04/2027")  # spans two years
        self.assertEqual(self.get("/api/pay-periods")["years"], ["2026"])
        for confirm in (None, "yes", 1, False):
            self.post("/api/pay-periods/delete-year", {"year": "2026", "confirm": confirm}, 400)
        self.post("/api/pay-periods/delete-year", {"year": "soon", "confirm": True}, 400)
        self.assertEqual(len(self.db.list_pay_periods()), 2)
        self.post("/api/pay-periods/delete-year", {"year": "2026", "confirm": True})
        self.assertEqual([p.pay_period for p in self.db.list_pay_periods()], ["26"])

    def test_restore_puts_back_only_missing_pay_periods(self):
        self.assertEqual(self.get("/api/pay-periods")["missing"], 0)
        self.assertFalse(self.backup_path.exists())  # looking never creates one
        backup = SocksDatabase(str(self.backup_path))
        backup.ensure_schema()
        for number, start, due, pay in (
            ("1", "01/04/2026", "01/15/2026", "01/30/2026"),  # different from the live #1
            ("2", "04/19/2026", "05/04/2026", "05/14/2026"),
            ("3", PERIOD_START, "04/20/2026", "04/30/2026"),  # same start as the live #1
            ("1", "04/04/2027", "04/19/2027", "05/13/2027"),  # the next #1
        ):
            backup.create_pay_period(number, start, due, pay)
        self.assertEqual(self.get("/api/pay-periods")["missing"], 2)
        self.assertEqual(
            self.post("/api/pay-periods/restore", {})["message"], "Restored 2 pay periods.")
        self.assertEqual(self.get("/api/pay-periods")["missing"], 0)
        self.assertEqual(
            [(p.pay_period, p.start_date) for p in self.db.list_pay_periods()],
            [("1", PERIOD_START), ("1", "04/04/2027"), ("2", "04/19/2026")])

    # ── Days off ─────────────────────────────────────────────────────────────

    def test_restore_puts_back_only_missing_days_off(self):
        self.assertEqual(self.get("/api/days-off")["missing"], [])
        self.assertFalse(self.backup_path.exists())  # looking never creates one
        backup = SocksDatabase(str(self.backup_path))
        backup.ensure_schema()
        for date in ("04/08/2026", "12/24/2026", "12/25/2026"):  # the first is already saved
            backup.create_invalid_date(date)
        self.post("/api/days-off/add", {"date": "2026-07-03"})  # not in the backup
        self.assertEqual(self.get("/api/days-off")["missing"], ["2026-12-24", "2026-12-25"])
        for message in ("Restored 2 days off.", "Restored 0 days off."):
            self.assertEqual(self.post("/api/days-off/restore", {})["message"], message)
        self.assertEqual(self.get("/api/days-off"), {
            "dates": ["2026-04-08", "2026-07-03", "2026-12-24", "2026-12-25"], "missing": []})

    def test_day_off_add_and_delete(self):
        self.post("/api/days-off/add", {"date": "2026-12-25"})
        self.assertEqual(self.get("/api/days-off")["dates"], ["2026-04-08", "2026-12-25"])
        for bad, message in (("2026-12-25", "already exists"), ("", "required"), ("2026-02-30", "real")):
            with self.subTest(bad=bad):
                self.assertIn(message, self.post("/api/days-off/add", {"date": bad}, 400)["error"])
        self.post("/api/days-off/delete", {"date": "2026-04-08"})
        self.post("/api/days-off/delete", {"date": "2026-04-08"}, 400)
        self.post("/api/days-off/delete-year", {"year": "20"}, 400)
        self.assertEqual(
            self.post("/api/days-off/delete-year", {"year": "2026"})["message"], "Deleted 1 day off from 2026.")
        self.assertEqual(self.db.list_invalid_dates(), [])


class NextPayPeriodTests(unittest.TestCase):
    """What the add form for pay periods starts with."""

    def periods(self):
        from src.utils.database import PayPeriod
        return [
            PayPeriod("25", "01/24/2027", "02/06/2027", "02/08/2027", "03/04/2027"),
            PayPeriod("24", "01/10/2027", "01/23/2027", "01/25/2027", "02/18/2027"),
        ]

    def test_next_pay_period_is_prefilled_from_the_latest_one(self):
        values = calendar_view.next_period_defaults(self.periods())
        self.assertEqual(values, {
            "number": "26", "start": "2027-02-07", "due": "2027-02-22", "pay": "2027-03-18",
        })

    def test_next_pay_period_wraps_to_the_first_number_after_the_last(self):
        from src.utils.database import PayPeriod
        latest = [PayPeriod("26", "12/27/2026", "01/09/2027", "01/11/2027", "02/04/2027")]
        values = calendar_view.next_period_defaults(latest)
        self.assertEqual((values["number"], values["start"]), ("1", "2027-01-10"))
        self.assertEqual(calendar_view.next_period_defaults([])["number"], "1")
