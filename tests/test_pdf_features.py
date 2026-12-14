import datetime as dt
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

from tests.support import (
    FakePayTable,
    FakeScheduleTable,
    SheetWriter,
    filenames,
    guide,
    use_guide_tables,
    weekly_schedule,
)


class PdfFeatureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def make_writer(self, emplid="90000001"):
        input_pdf = Path(filenames.asset_folder) / filenames.pdf_input_folder / filenames.starting_pdf
        return SheetWriter(str(input_pdf), "evans", "shawn", 1, emplid)

    def test_emplid_is_required_and_numeric(self):
        for emplid in ("", "abc", "１２３"):
            with self.subTest(emplid=emplid), self.assertRaises(ValueError):
                self.make_writer(emplid)

    def test_ca_checkbox_is_selected_in_form_before_flattening(self):
        with use_guide_tables(pay_table=FakePayTable()):
            sheet = self.make_writer()
            sheet.write_ca_checkbox()
            checkbox = next(
                annotation.get_object()
                for annotation in sheet.page.get("/Annots", [])
                if annotation.get_object().get("/T") == "CheckBox1[0]"
            )
        self.assertEqual(str(checkbox.get("/V")), "/1")

    def test_output_creates_missing_timesheets_folder(self):
        missing = Path(self.tmp.name) / "not-made-yet"
        with use_guide_tables(FakePayTable(), FakeScheduleTable(schedule=weekly_schedule())), \
             patch.object(filenames, "output_folder", str(missing)):
            sheet = self.make_writer()
            sheet.write_timesheet()
            sheet.output_timesheet("Evans_Timesheet_1.pdf")

        self.assertTrue((missing / "Evans_Timesheet_1.pdf").read_bytes().startswith(b"%PDF"))

    def test_split_shift_pdf_has_visible_labels_and_is_not_editable(self):
        schedule = weekly_schedule()
        schedule[4] = [("12PM", "2PM"), ("2:15PM", "3:15PM")]
        pay_table = FakePayTable()
        schedule_table = FakeScheduleTable(
            schedule=schedule, department="Math Department", dept_number="700-72", extension="0042")
        output_path = Path(self.tmp.name) / "Evans_Timesheet_1.pdf"

        with use_guide_tables(pay_table, schedule_table), \
             patch.object(filenames, "output_folder", self.tmp.name):
            sheet = self.make_writer()
            with patch.object(sheet, "update_field", wraps=sheet.update_field) as update_field:
                sheet.write_timesheet()
                sheet.output_timesheet(output_path.name)

        meal_field = SheetWriter.txt_field(guide.Indices.meal_period_indices.value[4])
        self.assertIn(call(meal_field, ""), update_field.call_args_list)
        self.assertEqual(len(sheet.split_shift_cells), 2)

        from pypdf import PdfReader

        reader = PdfReader(str(output_path))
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
            schedule_table.schedule[4],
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

        time_in = SheetWriter.txt_field(guide.Indices.time_in_out_indices.value[4][0])
        time_out = SheetWriter.txt_field(guide.Indices.time_in_out_indices.value[4][1])
        hours = SheetWriter.txt_field(guide.Indices.hours_worked_indices.value[4])
        self.assertIn(call(time_in, ""), update_field.call_args_list)
        self.assertIn(call(time_out, ""), update_field.call_args_list)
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

    def test_finished_pdf_has_no_leftovers_from_filling_it_in(self):
        with use_guide_tables(FakePayTable(), FakeScheduleTable(schedule=[[("9AM", "5PM")]] * 7)):
            sheet = self.make_writer()
            sheet.write_timesheet()
        self.assertLess(len(sheet.to_bytes()), 160_000)

    def test_preview_marks_say_the_same_as_the_pdf(self):
        from io import BytesIO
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
        template = Path(filenames.asset_folder) / filenames.pdf_input_folder / filenames.starting_pdf
        self.assertEqual(
            hashlib.sha256(template.read_bytes()).hexdigest(),
            "2b6b76f85c0f92a926665087ec937aaa450c4be09e837f3927230f019b5fa619",
        )


if __name__ == '__main__':
    unittest.main()
