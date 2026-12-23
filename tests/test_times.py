"""Reading typed times. The shifts are the same cases as frontend/src/time.test.ts."""

import unittest

from src.utils.times import read_shift, read_shifts, read_time


class TypedTimeTests(unittest.TestCase):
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

    def test_a_whole_day_on_one_line(self):
        for text, stored in (
            ("9-5", [("9AM", "5PM")]), ("9 to 5", [("9AM", "5PM")]), ("9to5", [("9AM", "5PM")]),
            ("9\u20135", [("9AM", "5PM")]), ("9 AM to 12:30 PM", [("9AM", "12:30PM")]),
            ("9-12, 1-5", [("9AM", "12PM"), ("1PM", "5PM")]),
            ("9 to noon and 1 to 5", [("9AM", "12PM"), ("1PM", "5PM")]),
            ("9 AM TO 12 PM, 1 PM TO 5 PM", [("9AM", "12PM"), ("1PM", "5PM")]), ("", []), ("  ", []),
        ):
            with self.subTest(text=text):
                self.assertEqual(read_shifts(text), stored)

    def test_a_line_that_is_not_hours(self):
        for text in ("9", "9-", "-5", "9-5,", "9-12-5", "off", "9 to soon", "25-5"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                read_shifts(text)


if __name__ == "__main__":
    unittest.main()
