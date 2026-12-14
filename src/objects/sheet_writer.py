from ..constants import guide
from ..constants.schedule import DAYS_PER_WEEK, weekday_index
from ..objects import clock
from ..utils import places
from ..utils.database import (
    ValidationError,
    format_pay_rate,
    normalize_shift_segments,
    normalize_weekday_segments,
    parse_time,
)
from functools import lru_cache
from io import BytesIO
from pathlib import Path
import re

# pypdf and reportlab are slow to import, so they load with the first timesheet
# (or ahead of it, with warm_up) instead of holding up the start of the app.


@lru_cache(maxsize=2)
def _unpacked_template(path: str, _modified: int) -> bytes:
    """The template without its compressed object streams.

    pypdf takes about three times as long to open the packed original, so it is
    unpacked once and every later timesheet starts from this copy.
    """
    from pypdf import PdfWriter

    buffer = BytesIO()
    PdfWriter(path).write(buffer)
    return buffer.getvalue()


def _open_template(path: str):
    from pypdf import PdfWriter

    return PdfWriter(BytesIO(_unpacked_template(path, Path(path).stat().st_mtime_ns)))


def warm_up(template: str) -> None:
    """Do the slow one-time work before the first timesheet needs it."""
    import reportlab.pdfgen.canvas  # noqa: F401

    _unpacked_template(template, Path(template).stat().st_mtime_ns)


class _Marks:
    """Stands in for a reportlab canvas and notes down what gets drawn.

    Takes only the calls SheetWriter makes. Positions are PDF points from the
    bottom left, the same as in the timesheet.
    """

    def __init__(self):
        self.items = []
        self.font, self.size, self.line_width = "", 0.0, 1.0

    def setFont(self, font, size):
        self.font, self.size = font, size

    def setLineWidth(self, width):
        self.line_width = width

    def setFillColorRGB(self, *_color):
        pass

    def setStrokeColorRGB(self, *_color):
        pass

    def _text(self, x, y, text, anchor):
        self.items.append({
            "kind": "text", "x": round(x, 2), "y": round(y, 2), "text": text,
            "size": self.size, "bold": self.font.endswith("Bold"), "anchor": anchor,
        })

    def drawString(self, x, y, text):
        self._text(x, y, text, "start")

    def drawCentredString(self, x, y, text):
        self._text(x, y, text, "middle")

    def drawRightString(self, x, y, text):
        self._text(x, y, text, "end")

    def line(self, x1, y1, x2, y2):
        self.items.append({
            "kind": "line", "x1": round(x1, 2), "y1": round(y1, 2),
            "x2": round(x2, 2), "y2": round(y2, 2), "width": self.line_width,
        })

    def rect(self, x, y, width, height, **_paint):
        """Always a white box that clears the line behind a split-shift time."""
        self.items.append({
            "kind": "clear", "x": round(x, 2), "y": round(y, 2),
            "width": round(width, 2), "height": round(height, 2),
        })


class SheetWriter:
    """Populate and flatten the employee timesheet PDF."""

    def __init__(
        self, input_file_name: str, last_name: str, first_name: str,
        pay_period: int, emplid: str, pay_table=None, schedule_table=None
    ):
        self.pay_table = pay_table or guide.Tables.pay_table.value
        self.schedule_table = schedule_table or guide.Tables.schedule_table.value
        self.writer = _open_template(input_file_name)
        self.page = self.writer.pages[0]
        # Looked up once here, because the form has over 150 fields.
        self.widgets = {
            str(widget["/T"]): widget
            for widget in (annotation.get_object() for annotation in self.page.get("/Annots", []))
            if widget.get("/Subtype") == "/Widget"
        }
        self.last_name = last_name
        self.first_name = first_name
        self.name = first_name + " " + last_name
        self.pay_period = pay_period
        self.emplid = emplid.strip()
        self.split_shift_cells = []
        if not self.emplid or not (self.emplid.isascii() and self.emplid.isdigit()):
            raise ValueError("EMPLID is required and must contain digits only.")
        self.dates = self.pay_table.get_period_dates(self.pay_period)

    def write_timesheet(self):
        '''Writes all needed information on the timesheet.'''

        self.write_last_name()
        self.write_first_name()
        self.write_pay_period()
        self.write_department()
        self.write_pay()
        self.write_department_number()
        self.write_department_extension()
        self.write_dates()
        self.write_hours()
        self.write_ca_checkbox()
        self.flatten_form()

    def write_ca_checkbox(self):
        """Select the College Assistant checkbox in the template."""
        from pypdf.generic import NameObject

        checkbox = self._widget(guide.Indices.ca_checkbox_name.value)
        checkbox[NameObject("/V")] = checkbox[NameObject("/AS")] = NameObject("/1")

    def _layers(self):
        return (
            self.draw_fields, self.draw_split_shifts, self.draw_emplid, self.draw_prepared_by,
        )

    def marks(self) -> list[dict]:
        """Everything drawn on the form, for showing the timesheet without a PDF viewer."""
        marks = _Marks()
        for draw in self._layers():
            draw(marks)
        return marks.items

    def flatten_form(self):
        """Paint everything into the page as one layer and remove editable widgets."""
        from pypdf import PdfReader
        from pypdf.generic import NameObject
        from reportlab.pdfgen import canvas

        overlay_buffer = BytesIO()
        overlay_canvas = canvas.Canvas(
            overlay_buffer,
            pagesize=(float(self.page.mediabox.width), float(self.page.mediabox.height)),
        )
        for draw in self._layers():
            overlay_canvas.saveState()
            overlay_canvas.setFillColorRGB(0, 0, 0)
            draw(overlay_canvas)
            overlay_canvas.restoreState()
        overlay_canvas.save()
        overlay_buffer.seek(0)
        self.page.merge_page(PdfReader(overlay_buffer).pages[0])

        self.writer.remove_annotations(subtypes="/Widget")
        self.writer.root_object.pop(NameObject("/AcroForm"), None)

    def draw_fields(self, overlay_canvas):
        """Draw the text of every filled field, and the X in the CA checkbox."""
        from reportlab.pdfbase import pdfmetrics

        for widget in self.widgets.values():
            if widget.get("/FT") != "/Tx":
                continue

            value = widget.get("/V")
            if not value:
                continue
            text = str(value)
            x0, y0, x1, y1 = (float(number) for number in widget["/Rect"])
            default_appearance = str(widget.get("/DA", ""))
            match = re.search(r"/[^\s]+\s+([\d.]+)\s+Tf", default_appearance)
            font_size = float(match.group(1)) if match else 10
            available_width = x1 - x0 - 4
            while font_size > 5 and pdfmetrics.stringWidth(
                text, "Helvetica", font_size
            ) > available_width:
                font_size -= 0.25
            if pdfmetrics.stringWidth(text, "Helvetica", font_size) > available_width:
                raise ValueError(f"Text does not fit in PDF field {widget.get('/T')}.")

            ascent, descent = pdfmetrics.getAscentDescent("Helvetica", font_size)
            baseline = (y0 + y1) / 2 - (ascent + descent) / 2
            overlay_canvas.setFont("Helvetica", font_size)
            alignment = int(widget.get("/Q", 0))
            if alignment == 1:
                overlay_canvas.drawCentredString((x0 + x1) / 2, baseline, text)
            elif alignment == 2:
                overlay_canvas.drawRightString(x1 - 2, baseline, text)
            else:
                overlay_canvas.drawString(x0 + 2, baseline, text)

        x0, y0, x1, y1 = self._field_rect(guide.Indices.ca_checkbox_name.value)
        overlay_canvas.setLineWidth(0.8)
        overlay_canvas.line(x0 + 2, y0 + 2, x1 - 2, y1 - 2)
        overlay_canvas.line(x0 + 2, y1 - 2, x1 - 2, y0 + 2)

    def draw_emplid(self, overlay_canvas):
        """Draw the required EMPLID over its printed line on the form."""

        from reportlab.pdfbase.pdfmetrics import stringWidth

        font_name = "Helvetica"
        font_size = 10
        line_left = 172
        line_width = 149
        text_width = stringWidth(self.emplid, font_name, font_size)
        text_x = line_left + max(0, (line_width - text_width) / 2)

        overlay_canvas.setFont(font_name, font_size)
        overlay_canvas.drawString(text_x, 554.5, self.emplid)

    def draw_prepared_by(self, overlay_canvas):
        """Print the employee's full name on the Prepared by line."""
        from reportlab.pdfbase.pdfmetrics import stringWidth

        name = f"{self.first_name.capitalize()} {self.last_name.capitalize()}"
        line_left, line_width, baseline = 28.8, 155.2, 63.5
        text_width = stringWidth(name, "Helvetica", 10)
        overlay_canvas.setFont("Helvetica", 10)
        overlay_canvas.drawString(
            line_left + (line_width - text_width) / 2, baseline, name
        )

    @staticmethod
    def txt_field(index: int) -> str:
        """Build the PDF form field path for a text field index."""
        return f"topmostSubform[0].Page1[0].TextField1[{index}]"

    def update_field(self, field: str, text: str):
        """Write text into a named PDF form field. flatten_form draws it."""
        from pypdf.generic import NameObject, TextStringObject

        self._widget(field)[NameObject("/V")] = TextStringObject(text)

    def _widget(self, field: str):
        widget = self.widgets.get(field.rsplit(".", 1)[-1])
        if widget is None:
            raise ValueError(f"PDF field {field} was not found.")
        return widget

    def write_last_name(self):
        '''Writes the person's last name to time the time sheet.'''

        last_name_field = SheetWriter.txt_field(guide.Indices.last_name_index.value)
        self.update_field(last_name_field, self.last_name.capitalize())

    def write_first_name(self):
        '''Write this person's first name to the time sheet.'''

        first_name_field = SheetWriter.txt_field(guide.Indices.first_name_index.value)
        self.update_field(first_name_field, self.first_name.capitalize())

    def write_pay_period(self):
        """Write the pay period and its date range."""
        pay_table = self.pay_table
        pay_period_field = SheetWriter.txt_field(
            guide.Indices.pay_period_index.value
        )
        pay_period_string = (
            f"{self.pay_period}: {pay_table.start_date_string(self.pay_period)} - "
            f"{pay_table.end_date_string(self.pay_period)}"
        )
        self.update_field(pay_period_field, pay_period_string)

    def write_department(self):
        """Write the employee's department."""
        self._write_guide_field(
            guide.Indices.dept_index.value, guide.LearningCenter.lc_dept_name.value
        )

    def write_pay(self):
        """Write the employee's own hourly pay rate."""
        rate = format_pay_rate(self.schedule_table.get_pay_rate(self.name))
        self._write_guide_field(guide.Indices.rate_index.value, rate)

    def write_department_number(self):
        """Write the department number."""
        budget = self.schedule_table.get_budget(self.name)
        department_number = f"{guide.LearningCenter.lc_dept_prefix.value}-{budget}"
        self._write_guide_field(
            guide.Indices.dept_num_index.value, department_number
        )

    def write_department_extension(self):
        """Write the department extension."""
        self._write_guide_field(
            guide.Indices.dept_ext_index.value, guide.LearningCenter.lc_dept_ext.value
        )

    def _write_guide_field(self, index: int, value: str) -> None:
        self.update_field(SheetWriter.txt_field(index), value)

    def write_dates(self):
        '''Writes all fourteen days of the current pay period to the timesheet.'''

        for day, day_index in enumerate(guide.Indices.date_indices.value):
            date_field = SheetWriter.txt_field(day_index)
            date_string = self.pay_table.date_str(self.dates[day])
            self.update_field(date_field, date_string)

    def write_hours(self):
        schedule_table = self.schedule_table
        schedule = schedule_table.get(self.name)
        invalid_dates = set(self.pay_table.get_invalid_dates())
        missed_days = schedule_table.get_missed_days(self.name)
        missed_split_shifts = schedule_table.get_missed_split_shifts(self.name)
        extra_days = schedule_table.get_extra_days(self.name)
        week_totals = [0.0] * len(guide.Indices.sub_totals_indices.value)

        for index, date in enumerate(self.dates):
            segments, worked = self._segments_for_date(
                date,
                schedule[weekday_index(date)],
                invalid_dates,
                missed_days,
                missed_split_shifts,
                extra_days,
            )
            if not worked:
                continue

            hours = round(
                sum(clock.Clock(start) - clock.Clock(end) for start, end in segments),
                2,
            )
            week_totals[index // DAYS_PER_WEEK] += hours
            self._write_worked_day(index, segments, hours)

        self._write_totals(week_totals)

    @staticmethod
    def _segments_for_date(
        date, scheduled_segments, invalid_dates, missed_days,
        missed_split_shifts, extra_days,
    ):
        extra_shift = extra_days.get(date)
        if extra_shift:
            try:
                return list(normalize_shift_segments(extra_shift)), True
            except ValidationError as exc:
                raise ValidationError(f"{date.strftime('%m/%d')}: {exc}") from exc

        # Saved schedules are checked again here, so a bad row in the database
        # can never produce negative or double-counted hours on a timesheet.
        scheduled = normalize_weekday_segments(weekday_index(date), scheduled_segments)
        missed_segments = {
            tuple(parse_time(value) for value in segment)
            for segment in missed_split_shifts.get(date, set())
        }
        segments = [
            segment for segment in scheduled
            if segment not in missed_segments
        ]
        worked = bool(segments) and date not in invalid_dates and date not in missed_days
        return segments, worked

    def _write_worked_day(self, index: int, segments, hours: float) -> None:
        time_in_index, time_out_index = guide.Indices.time_in_out_indices.value[index]
        time_in_field = SheetWriter.txt_field(time_in_index)
        time_out_field = SheetWriter.txt_field(time_out_index)

        if len(segments) == 1:
            self.update_field(time_in_field, segments[0][0])
            self.update_field(time_out_field, segments[0][1])
        else:
            self.update_field(time_in_field, "")
            self.update_field(time_out_field, "")
            meal_index = guide.Indices.meal_period_indices.value[index]
            self.update_field(SheetWriter.txt_field(meal_index), "")
            self.split_shift_cells.append(
                (
                    self._field_rect(time_in_field),
                    self._field_rect(time_out_field),
                    tuple(segments),
                )
            )

        hours_text = f"{hours:g}"
        self.update_field(
            SheetWriter.txt_field(guide.Indices.hours_worked_indices.value[index]),
            hours_text,
        )
        self.update_field(
            SheetWriter.txt_field(guide.Indices.total_indices.value[index]),
            hours_text,
        )

    def _write_totals(self, week_totals: list[float]) -> None:
        for total, indices in zip(week_totals, guide.Indices.sub_totals_indices.value):
            for index in indices:
                self.update_field(SheetWriter.txt_field(index), f"{total:g}")

        total_hours = sum(week_totals)
        for index in guide.Indices.total_hours_index.value:
            self.update_field(SheetWriter.txt_field(index), f"{total_hours:g}")

    def draw_split_shifts(self, overlay_canvas):
        """Draw paired times diagonally in the Time In and Time Out cells."""
        overlay_canvas.setStrokeColorRGB(0, 0, 0)
        overlay_canvas.setLineWidth(0.65)

        for time_in_rect, time_out_rect, segments in self.split_shift_cells:
            starts = [segment[0] for segment in segments]
            ends = [segment[1] for segment in segments]
            self._draw_diagonal_times(
                overlay_canvas, time_in_rect, starts
            )
            self._draw_diagonal_times(
                overlay_canvas, time_out_rect, ends
            )

    def _field_rect(self, field: str) -> tuple[float, float, float, float]:
        return tuple(float(value) for value in self._widget(field)["/Rect"])

    @staticmethod
    def _draw_diagonal_times(overlay_canvas, rect, times):
        from reportlab.pdfbase.pdfmetrics import stringWidth

        x0, y0, x1, y1 = rect
        available_width = x1 - x0 - 5
        labels = list(times)
        font_size = 7.0
        while font_size > 5.0 and max(
            stringWidth(label, "Helvetica-Bold", font_size) for label in labels
        ) > available_width:
            font_size -= 0.25
        if max(
            stringWidth(label, "Helvetica-Bold", font_size) for label in labels
        ) > available_width:
            raise ValueError("A split-shift time label does not fit in its PDF cell.")

        overlay_canvas.line(x0 + 1, y0 + 0.5, x1 - 1, y1 - 2)
        overlay_canvas.setFont("Helvetica-Bold", font_size)
        first_width = stringWidth(labels[0], "Helvetica-Bold", font_size)
        first_x, first_y = x0 + 2, y1 - font_size - 1.5
        second_width = stringWidth(labels[1], "Helvetica-Bold", font_size)
        second_x, second_y = x1 - second_width - 2, y0 + 2.5
        overlay_canvas.setFillColorRGB(1, 1, 1)
        for x, y, text_width in (
            (first_x, first_y, first_width),
            (second_x, second_y, second_width),
        ):
            overlay_canvas.rect(x - 0.5, y - 0.5, text_width + 1, font_size + 1, fill=1, stroke=0)
        overlay_canvas.setFillColorRGB(0, 0, 0)
        overlay_canvas.drawString(first_x, first_y, labels[0])
        overlay_canvas.drawString(second_x, second_y, labels[1])

    def output_timesheet(self, output_file_name: str):
        '''Creates a file with the timesheet stored in PDF form.'''

        output_folder = places.timesheets()
        output_folder.mkdir(parents=True, exist_ok=True)
        self.set_title(Path(output_file_name).stem)
        self.writer.write(output_folder / output_file_name)

    def set_title(self, title: str):
        """Set the PDF's document title.

        Browser viewers use it as the file name for "Save to Drive" and
        similar actions, so it must match the timesheet's file name instead
        of the template's own title.
        """

        self.writer.add_metadata({"/Title": title})

    def to_bytes(self, title: str | None = None) -> bytes:
        """Return the finished timesheet PDF as bytes."""

        if title:
            self.set_title(title)
        buffer = BytesIO()
        self.writer.write(buffer)
        return buffer.getvalue()
