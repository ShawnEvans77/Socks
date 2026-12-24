import datetime as dt
import hashlib
import unittest
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from threading import Barrier
from unittest.mock import call, patch

from tests.support import (
    PERIOD,
    pay_table as FakePayTable,
    schedule_table as FakeScheduleTable,
    SheetWriter,
    filenames,
    guide,
    use_guide_tables,
    weekly_schedule,
)
from src.objects import sheet_writer
from src.utils import places


TEMPLATE = str(Path(filenames.asset_folder) / filenames.pdf_input_folder / filenames.starting_pdf)


class PdfFeatureTests(unittest.TestCase):
    def make_writer(self, emplid="90000001", last="evans", first="shawn"):
        return SheetWriter(TEMPLATE, last, first, PERIOD, emplid)

    def test_emplid_is_required_and_numeric(self):
        for emplid in ("", "abc", "１２３"):
            with self.subTest(emplid=emplid), self.assertRaises(ValueError):
                self.make_writer(emplid)

    def test_split_shift_pdf_has_visible_labels_and_is_not_editable(self):
        schedule = weekly_schedule()
        schedule[4] = [("12PM", "2PM"), ("2:15PM", "3:15PM")]
        pay_table = FakePayTable()
        schedule_table = FakeScheduleTable(
            schedule=schedule, department="Math Department", dept_number="700-72", extension="0042")

        with use_guide_tables(pay_table, schedule_table):
            sheet = self.make_writer()
            sheet.write_timesheet()

        self.assertEqual(len(sheet.split_shift_cells), 2)

        from pypdf import PdfReader

        reader = PdfReader(BytesIO(sheet.to_bytes(title="Evans_Timesheet_1")))
        self.assertIsNone(reader.get_fields())
        self.assertFalse(
            any(
                annotation.get_object().get("/Subtype") == "/Widget"
                for annotation in reader.pages[0].get("/Annots", [])
            )
        )
        text = reader.pages[0].extract_text() or ""
        for expected in (
            "Math Department",
            "700-72",
            "0042",
            "Prepared by",
            "Shawn Evans",
            "90000001",
            "12PM",
            "2PM",
            "2:15PM",
            "3:15PM",
        ):
            with self.subTest(text=expected):
                self.assertIn(expected, text)
        for old in ("Learning Center", "885", "5821"):
            self.assertNotIn(old, text)
        self.assertEqual(reader.metadata.title, "Evans_Timesheet_1")

    def test_missed_split_interval_displays_remaining_interval_as_single_shift(self):
        schedule = weekly_schedule()
        schedule[4] = [("12PM", "2PM"), ("2:15PM", "3:15PM")]
        schedule_table = FakeScheduleTable(schedule=schedule)
        missed_date = dt.datetime(2026, 4, 9)
        schedule_table.add_missed_split_shifts(
            "Shawn Evans", {missed_date: {("12PM", "2PM")}}
        )

        with use_guide_tables(FakePayTable(), schedule_table):
            sheet = self.make_writer()
            with patch.object(sheet, "update_field", wraps=sheet.update_field) as update_field:
                sheet.write_hours()

        first_thursday_in = SheetWriter.txt_field(
            guide.Indices.time_in_out_indices.value[4][0]
        )
        first_thursday_out = SheetWriter.txt_field(
            guide.Indices.time_in_out_indices.value[4][1]
        )
        self.assertIn(call(first_thursday_in, "2:15PM"), update_field.call_args_list)
        self.assertIn(call(first_thursday_out, "3:15PM"), update_field.call_args_list)
        self.assertEqual(len(sheet.split_shift_cells), 1)
        self.assertEqual(
            schedule_table.get("Shawn Evans")[4],
            [("12PM", "2PM"), ("2:15PM", "3:15PM")],
        )

    def test_extra_split_day_is_written_as_split_hours(self):
        schedule_table = FakeScheduleTable()
        date = dt.datetime(2026, 4, 9)
        schedule_table.add_extra_days(
            "Shawn Evans",
            {date: [("12PM", "2PM"), ("2:15PM", "3:15PM")]},
        )

        with use_guide_tables(FakePayTable(), schedule_table):
            sheet = self.make_writer()
            with patch.object(sheet, "update_field", wraps=sheet.update_field) as update_field:
                sheet.write_hours()

        hours = SheetWriter.txt_field(guide.Indices.hours_worked_indices.value[4])
        self.assertIn(call(hours, "3"), update_field.call_args_list)
        self.assertEqual(
            sheet.split_shift_cells[0][2],
            (("12PM", "2PM"), ("2:15PM", "3:15PM")),
        )

    def test_unknown_field_is_an_error(self):
        with use_guide_tables(pay_table=FakePayTable()), self.assertRaises(ValueError):
            self.make_writer().update_field(SheetWriter.txt_field(999), "lost")

    def test_one_timesheet_never_shows_up_in_the_next(self):
        field = SheetWriter.txt_field(guide.Indices.last_name_index.value)
        with use_guide_tables(pay_table=FakePayTable()):
            first, second = self.make_writer(), self.make_writer()
            first.update_field(field, "Evans")
        self.assertIsNone(second._widget(field).get("/V"))

    def finished(self, number):
        """A timesheet that differs for every number, and what was drawn on it."""
        shift = [(f"{number % 11 + 1}AM", f"{number % 7 + 1}PM"), ("8PM", "9PM")][: number % 2 + 1]
        table = FakeScheduleTable(name=f"Shawn Number{number}", schedule=[shift] * 7)
        sheet = SheetWriter(
            TEMPLATE, f"Number{number}", "Shawn", PERIOD, str(90000000 + number),
            pay_table=FakePayTable(), schedule_table=table,
        )
        sheet.write_timesheet()
        return sheet.to_bytes(title=f"Number {number}"), sheet.marks()

    def test_timesheets_made_one_after_another_or_together_come_out_the_same(self):
        def forget():
            sheet_writer._read_template.cache_clear()

        alone = []
        for number in range(12):
            forget()
            alone.append(self.finished(number))
        self.assertEqual(len({pdf for pdf, _ in alone}), 12)

        forget()
        self.assertEqual([self.finished(number) for number in range(12)], alone)

        # Every thread starts at once on a template nobody has read, along with warm_up.
        forget()
        together = Barrier(13)

        def start(work, *args):
            together.wait(30)
            return work(*args)

        with ThreadPoolExecutor(13) as pool:
            warming = pool.submit(start, sheet_writer.warm_up, TEMPLATE)
            made = [pool.submit(start, self.finished, number) for number in range(12)]
            warming.result(60)
            self.assertEqual([each.result(60) for each in made], alone)
        self.assertEqual(self.finished(3), alone[3])

    def drawn(self, sheet):
        return [mark["text"] for mark in sheet.marks() if mark["kind"] == "text"]

    def test_the_checkbox_and_split_shifts_are_drawn_inside_their_boxes(self):
        schedule = weekly_schedule()
        schedule[4] = [("9AM", "10AM"), ("2PM", "4PM")]
        with use_guide_tables(FakePayTable(), FakeScheduleTable(schedule=schedule)):
            sheet = self.make_writer()
            sheet.write_timesheet()
        marks = sheet.marks()
        left, bottom, right, top = sheet._field_rect(guide.Indices.ca_checkbox_name.value)
        self.assertEqual(len([
            mark for mark in marks if mark["kind"] == "line"
            and left < mark["x1"] < mark["x2"] < right and bottom < mark["y1"] < top
        ]), 2)
        cells = [cell for *pair, _ in sheet.split_shift_cells for cell in pair]
        self.assertEqual(len(cells), 4)  # in and out, on both Thursdays
        for left, bottom, right, top in cells:
            inside = [
                mark for mark in marks if mark["kind"] == "line" and mark["x1"] == round(left + 1, 2)
                and mark["y1"] == round(bottom + 0.5, 2)
            ]
            self.assertEqual(len(inside), 1)
            self.assertEqual(len([
                mark for mark in marks if mark["kind"] == "text" and mark["bold"]
                and left < mark["x"] < right and bottom < mark["y"] < top
            ]), 2)

    def test_names_keep_their_own_capitals(self):
        for first, last, shown_first, shown_last in (
            ("Ronald", "McDonald", "Ronald", "McDonald"), ("sinead", "O'Neil", "Sinead", "O'Neil"),
            ("Mary Ann", "Smith", "Mary Ann", "Smith"), ("mary ann", "smith", "Mary Ann", "Smith"),
            ("SHAWN", "EVANS", "Shawn", "Evans"), ("MARY-ANN", "O'NEIL III", "Mary-Ann", "O'Neil III"),
            ("JP", "Morales", "JP", "Morales"), ("John", "Smith III", "John", "Smith III"),
            ("john", "smith iv", "John", "Smith IV"), ("Maria", "Garcia Lopez", "Maria", "Garcia Lopez"),
            ("shawn", "o'neil", "Shawn", "O'neil"), ("Mary-Jane", "Li", "Mary-Jane", "Li"),
            ("J.", "Lee", "J.", "Lee"), ("shawn", "mcDonald", "Shawn", "McDonald"),
            ("Nadia de la", "Cruz", "Nadia de la", "Cruz"), ("vincent van", "gogh", "Vincent van", "Gogh"),
        ):
            with self.subTest(name=f"{first} {last}"), \
                 use_guide_tables(FakePayTable(), FakeScheduleTable(name=f"{first} {last}")):
                sheet = self.make_writer(last=last, first=first)
                sheet.write_details()
                drawn = self.drawn(sheet)
            for expected in (shown_first, shown_last, f"{shown_first} {shown_last}"):
                self.assertIn(expected, drawn)

    def with_name(self, first, last, **details):
        table = FakeScheduleTable(name=f"{first} {last}", **details)
        with use_guide_tables(FakePayTable(), table):
            sheet = self.make_writer(last=last, first=first)
            sheet.write_timesheet()
        return sheet

    def text_of(self, sheet):
        from pypdf import PdfReader

        return PdfReader(BytesIO(sheet.to_bytes())).pages[0].extract_text()

    def test_long_names_stay_on_the_prepared_by_line(self):
        from reportlab.pdfbase.pdfmetrics import stringWidth

        for first, last, size in (
            ("Shawn", "Evans", 10), ("Maria-Fernanda Alejandra Guadalupe", "Rodriguez-Villanueva", None),
        ):
            with self.subTest(last=last):
                name = self.with_name(first, last).marks()[-1]
                self.assertEqual(name["text"], f"{first} {last}")
                end = name["x"] + stringWidth(name["text"], "Helvetica", name["size"])
                self.assertGreaterEqual(name["x"], 28.79)
                self.assertLessEqual(end, 28.8 + 155.21)
                if size:
                    self.assertEqual(name["size"], size)

    @unittest.skipUnless((places.system_fonts() / "arial.ttf").is_file(), "needs the fonts of Windows")
    def test_names_from_other_alphabets_are_readable_in_the_pdf(self):
        for first, last in (("Nguyễn", "Łukasz"), ("Иван", "Петров"), ("Şükrü", "Çağlar")):
            with self.subTest(name=f"{first} {last}"):
                text = self.text_of(self.with_name(first, last, department="Bölüm Ş"))
                for expected in (first, last, f"{first} {last}", "Bölüm Ş", "90000001"):
                    self.assertIn(expected, text)
                self.assertNotIn("■", text)
        # A name typed as separate letters and accents is the same name.
        self.assertIn("Léa", self.text_of(self.with_name("Le\u0301a", "Test")))

    def test_the_first_font_that_has_every_letter_is_used(self):
        files = [file for file in sheet_writer._FONT_FILES if (places.system_fonts() / file).is_file()]
        for text, file in (("李 小龙", "msyh.ttc"), ("김 민준", "malgun.ttf")):
            if file in files:
                with self.subTest(text=text):
                    self.assertIn(sheet_writer._font_for(text), {Path(each).stem for each in files})
        self.assertEqual(sheet_writer._font_for("Zoë D’Angelo"), "Helvetica")

    def test_letters_no_font_can_print_are_refused_and_never_boxes(self):
        for first, last in (("محمد", "علي"), ("Ada", "😀")):
            with self.subTest(last=last):
                with self.assertRaises(ValueError) as caught:
                    self.with_name(first, last).to_bytes()
                self.assertIn("The PDF can't print “", str(caught.exception))
        with patch.object(sheet_writer, "_windows_font", return_value=None):
            with self.assertRaisesRegex(ValueError, "Nguyễn"):
                self.with_name("Nguyễn", "Test").to_bytes()

    def test_a_split_day_is_rounded_once_and_totals_have_two_decimals(self):
        schedule = weekly_schedule()
        schedule[1] = schedule[2] = schedule[3] = [("12PM", "2:10PM"), ("2:20PM", "3:30PM")]
        with use_guide_tables(FakePayTable(), FakeScheduleTable(schedule=schedule)):
            sheet = self.make_writer()
            with patch.object(sheet, "update_field", wraps=sheet.update_field) as update_field:
                sheet.write_hours()
        written = {written.args[0]: written.args[1] for written in update_field.call_args_list}
        hours = guide.Indices.hours_worked_indices.value
        self.assertEqual([written[SheetWriter.txt_field(hours[day])] for day in (1, 2, 3)], ["3.33"] * 3)
        for index in (*sum(guide.Indices.sub_totals_indices.value, ()),):
            self.assertEqual(written[SheetWriter.txt_field(index)], "9.99")
        for index in guide.Indices.total_hours_index.value:
            self.assertEqual(written[SheetWriter.txt_field(index)], "19.98")

    def test_finished_pdf_has_no_leftovers_from_filling_it_in(self):
        with use_guide_tables(FakePayTable(), FakeScheduleTable(schedule=[[("9AM", "5PM")]] * 7)):
            sheet = self.make_writer()
            sheet.write_timesheet()
        self.assertLess(len(sheet.to_bytes()), 160_000)

    def test_preview_marks_say_the_same_as_the_pdf(self):
        from pypdf import PdfReader

        schedule = [[("9AM", "11:15AM"), ("12:30PM", "5:45PM")]] * 3 + [[("1PM", "5PM")]] * 4
        with use_guide_tables(FakePayTable(), FakeScheduleTable(schedule=schedule)):
            sheet = self.make_writer()
            blank = PdfReader(BytesIO(sheet.to_bytes())).pages[0].extract_text()
            sheet.write_timesheet()
        filled = PdfReader(BytesIO(sheet.to_bytes())).pages[0].extract_text()
        marks = [mark["text"] for mark in sheet.marks() if mark["kind"] == "text"]
        self.assertIn("90000001", marks)

        # pypdf versions disagree on where the spaces between words go, so leave them out.
        def letters(text):
            return "".join(text.split())

        for mark in marks:
            self.assertIn(letters(mark), letters(filled))
        self.assertEqual(sorted(letters(blank + "".join(marks))), sorted(letters(filled)))

    def test_preview_picture_was_made_from_this_template(self):
        """frontend/src/blank-timesheet.webp is a picture of the template without its
        fields (1224 by 1584). If the template changes, make a new one, then update this."""
        self.assertEqual(
            hashlib.sha256(Path(TEMPLATE).read_bytes()).hexdigest(),
            "2b6b76f85c0f92a926665087ec937aaa450c4be09e837f3927230f019b5fa619",
        )
