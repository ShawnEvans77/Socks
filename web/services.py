"""Prompt-free timesheet logic shared by the web and terminal apps.

Everything here takes plain values and returns plain values (or raises
``ValidationError``), so no request can leak state into another one.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

from src.constants.payroll import DEFAULT_DEPARTMENT, DEFAULT_DEPT_NUMBER, DEFAULT_EXTENSION
from src.constants.schedule import DAYS_PER_WEEK, weekday_index
from src.objects.clock import Clock
from src.objects.sheet_writer import SheetWriter
from src.utils.times import not_a_time
from src.utils.database import (
    DATE_FORMAT,
    ValidationError,
    normalize_shift_segments,
    parse_date,
    parse_time,
    time_minutes,
)

_INPUT_TIME = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?")
_INPUT_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


# ─── Time and date conversion ────────────────────────────────────────────────

def time_from_input(value: str | None) -> str:
    """Turn a browser time ("14:15") or typed time ("2:15PM") into Socks format."""

    value = (value or "").strip()
    match = _INPUT_TIME.fullmatch(value)
    if not match:
        return parse_time(value)

    hour, minute = int(match.group(1)), match.group(2)
    meridiem = "AM" if hour < 12 else "PM"
    hour = hour % 12 or 12
    return parse_time(f"{hour}{meridiem}" if minute == "00" else f"{hour}:{minute}{meridiem}")


def date_from_input(value: str | None, label: str = "Date") -> str:
    """Turn a browser date ("2026-11-13") or typed MM/DD/YYYY into MM/DD/YYYY."""

    value = (value or "").strip()
    if not value:
        raise ValidationError(f"{label} is required.")
    if _INPUT_DATE.fullmatch(value):
        try:
            value = dt.datetime.strptime(value, "%Y-%m-%d").strftime(DATE_FORMAT)
        except ValueError as exc:
            raise ValidationError(f"{label} is not a real calendar date.") from exc
    try:
        return parse_date(value)
    except ValidationError as exc:
        raise ValidationError(f"{label}: {exc}") from exc


def parse_intervals(start1, end1, start2, end2) -> tuple[tuple[str, str], ...]:
    """Validate up to two start/end pairs. All blank means no work."""

    raw = [(value or "").strip() for value in (start1, end1, start2, end2)]
    first, second = raw[:2], raw[2:]

    if any(first) != all(first) or any(second) != all(second):
        raise ValidationError("Each shift needs both a start time and an end time.")
    if any(second) and not any(first):
        raise ValidationError("Fill in the first shift before adding a second one.")

    names = ("Start time", "End time", "Second shift start time", "Second shift end time")
    read = []
    for name, value in zip(names, raw):
        try:
            read.append(time_from_input(value) if value else "")
        except ValidationError:
            raise ValidationError(not_a_time(value, name)) from None
    segments = [(read[at], read[at + 1]) for at in (0, 2) if read[at]]
    return normalize_shift_segments(segments)


def format_time(value: str) -> str:
    """Show a stored time the way the hours fields write it: "2:15PM" as "2:15 PM"."""

    return re.sub(r"\s*([AP]M)$", r" \1", value.strip().upper())


def format_shifts(segments) -> str:
    return ", ".join(f"{format_time(start)} to {format_time(end)}" for start, end in segments)


def shift_minutes(segments) -> int:
    """Total minutes, leaving out a stored shift that can't be read."""

    total = 0
    for start, end in segments:
        try:
            total += max(0, time_minutes(end) - time_minutes(start))
        except ValidationError:
            continue
    return total


def shift_fields(segments) -> list[str]:
    """The four Start and End values for one day, blank where there is no shift."""

    times = [format_time(value) for segment in segments[:2] for value in segment]
    return times + [""] * (4 - len(times))


def join_words(words) -> str:
    """["Mon", "Tue", "Wed"] as "Mon, Tue and Wed"."""

    words = list(words)
    return " and ".join([", ".join(words[:-1]), words[-1]] if len(words) > 1 else words)


def join_days(names) -> str:
    """Join day names. "Tue, Dec 1" loses its comma when it isn't the only one."""

    names = list(names)
    return join_words(name.replace(",", "") for name in names) if len(names) > 1 else join_words(names)


# ─── Names ───────────────────────────────────────────────────────────────────

def normalized_name(name: str) -> str:
    return " ".join((name or "").split()).casefold()


def find_employee(employees, name: str):
    target = normalized_name(name)
    if not target:
        return None
    return next(
        (employee for employee in employees if normalized_name(employee.name) == target),
        None,
    )


def department_defaults(employees) -> dict[str, str]:
    """What a new employee starts with: the department of the person added last,
    since people sharing a copy of Socks usually share one."""

    if employees:
        last = employees[-1]
        return {"department": last.department, "dept_number": last.dept_number, "extension": last.extension}
    return {
        "department": DEFAULT_DEPARTMENT,
        "dept_number": DEFAULT_DEPT_NUMBER,
        "extension": DEFAULT_EXTENSION,
    }


def split_name(name: str) -> tuple[str, str]:
    """Return (first, last); everything before the final word is the first name."""

    parts = name.split()
    if len(parts) < 2:
        return "", "".join(parts)
    return " ".join(parts[:-1]), parts[-1]


def timesheet_file_name(name: str, pay_period: int, start: dt.date) -> str:
    """"Shawn_Evans_Timesheet_22_2026.pdf". The whole name, so people who share a last
    name don't replace each other's, and the year, because the numbers come round again."""

    words = [re.sub(r"[^\w-]", "", word) for word in name.split()]
    safe_name = "_".join(word[:1].upper() + word[1:] for word in words if word) or "Employee"
    return f"{safe_name}_Timesheet_{int(pay_period)}_{start.year}.pdf"


def old_timesheet_file_name(name: str, pay_period: int) -> str:
    """What version 1.1 and earlier called it, to recognize timesheets saved then."""

    _, last = split_name(name)
    safe_last = re.sub(r"[^\w-]", "", last) or "Employee"
    return f"{safe_last.capitalize()}_Timesheet_{int(pay_period)}.pdf"


# ─── Pay periods ─────────────────────────────────────────────────────────────

def current_pay_period(pay_table, today: dt.date | None = None) -> int | None:
    """Return the pay period containing today, including its final day."""

    today = today or dt.date.today()
    for pay_period, (start, end) in sorted(pay_table.get_pay_dict().items()):
        if start.date() <= today <= end.date():
            return int(pay_period)
    return None


# ─── The fourteen days of a timesheet ────────────────────────────────────────

@dataclass
class Day:
    index: int
    date: dt.datetime
    scheduled: tuple[tuple[str, str], ...]
    is_holiday: bool
    mode: str = "normal"  # normal, missed or custom
    skipped: set[int] = field(default_factory=set)
    error: str = ""
    worked: tuple[tuple[str, str], ...] = ()
    hours: float = 0

    @property
    def name(self) -> str:
        return f"{self.date:%a}, {self.date:%b} {self.date.day}"

    @property
    def works_by_default(self) -> bool:
        return bool(self.scheduled) and not self.is_holiday


@dataclass
class Changes:
    """One timesheet's exceptions to the saved weekly schedule."""

    missed_days: set = field(default_factory=set)
    missed_split_shifts: dict = field(default_factory=dict)
    extra_days: dict = field(default_factory=dict)


@dataclass
class Summary:
    week_totals: list[float]
    total: float


def build_days(pay_table, schedule, pay_period: int) -> list[Day]:
    invalid_dates = set(pay_table.get_invalid_dates())
    return [
        Day(
            index=index,
            date=date,
            scheduled=tuple(tuple(segment) for segment in schedule[weekday_index(date)]),
            is_holiday=date in invalid_dates,
        )
        for index, date in enumerate(pay_table.get_period_dates(pay_period))
    ]


def apply_answers(days: list[Day], answers) -> Changes:
    """Read what the person said about each different day.

    ``answers`` is JSON from the browser: one entry per changed day, with "day"
    (0 to 13), "kind" ("missed", "part" or "custom"), and "skipped" or "times".
    A problem is written on its day, and a list that makes no sense at all raises
    ValidationError. Nothing about anyone's hours is ever guessed.
    """

    changes = Changes()
    if not isinstance(answers, list):
        raise ValidationError("The answers couldn't be read.")

    seen = set()
    for answer in answers:
        index = answer.get("day") if isinstance(answer, dict) else None
        if type(index) is not int or not 0 <= index < len(days):
            raise ValidationError("The answers couldn't be read.")
        day = days[index]
        if index in seen:
            day.error = "You gave two answers for this day. Pick one."
            continue
        seen.add(index)
        try:
            _apply_answer(day, answer, changes)
        except ValidationError as exc:
            day.error = str(exc)
    return changes


def _apply_answer(day: Day, answer: dict, changes: Changes) -> None:
    kind = answer.get("kind")

    if kind == "custom":
        times = answer.get("times")
        readable = isinstance(times, list) and len(times) == 4 and all(
            isinstance(time, str) for time in times
        )
        segments = parse_intervals(*times) if readable else ()
        if not segments:
            raise ValidationError("Enter the hours you worked on this day.")
        day.mode = "custom"
        changes.extra_days[day.date] = segments

    elif kind in ("missed", "part") and not day.works_by_default:
        raise ValidationError("Nothing was scheduled on this day, so there is nothing to miss.")

    elif kind == "missed":
        day.mode = "missed"
        changes.missed_days.add(day.date)

    elif kind == "part":
        skipped = answer.get("skipped")
        numbers = range(len(day.scheduled))
        if len(numbers) < 2 or not isinstance(skipped, list) or not skipped or not all(
            type(number) is int and number in numbers for number in skipped
        ):
            raise ValidationError("Pick which shift you missed.")
        day.skipped = set(skipped)
        changes.missed_split_shifts[day.date] = {day.scheduled[number] for number in day.skipped}

    else:
        raise ValidationError("Say what happened on this day.")


def mark_changes(days: list[Day], changes: Changes) -> None:
    """Note on each day what ``changes`` says, for answers collected in the terminal."""

    for day in days:
        missed_shifts = changes.missed_split_shifts.get(day.date, ())
        if day.date in changes.extra_days:
            day.mode = "custom"
        elif day.date in changes.missed_days:
            day.mode = "missed"
        else:
            day.skipped = {n for n, shift in enumerate(day.scheduled) if shift in missed_shifts}


def summarize(days: list[Day], changes: Changes) -> Summary:
    """Work out each day's hours exactly the way the PDF writer does."""

    invalid_dates = {day.date for day in days if day.is_holiday}
    week_totals = [0.0] * max(1, -(-len(days) // DAYS_PER_WEEK))

    for day in days:
        segments, worked = SheetWriter._segments_for_date(
            day.date,
            day.scheduled,
            invalid_dates,
            changes.missed_days,
            changes.missed_split_shifts,
            changes.extra_days,
        )
        if not worked:
            day.worked, day.hours = (), 0
            continue
        day.worked = tuple(segments)
        day.hours = round(
            sum(Clock(start) - Clock(end) for start, end in segments), 2
        )
        week_totals[day.index // DAYS_PER_WEEK] += day.hours

    return Summary(week_totals, sum(week_totals))


def describe_changes(days: list[Day]) -> list[tuple[str, str]]:
    """What was different, as (kind, sentence) pairs for the result page."""

    lines = []
    missed = [
        day.name for day in days
        if day.mode == "missed" or (day.skipped and len(day.skipped) == len(day.scheduled))
    ]
    if len(missed) > 3:
        lines.append(("missed", f"You missed {len(missed)} days"))
    elif missed:
        lines.append(("missed", f"You missed {join_days(missed)}"))
    for day in days:
        if day.skipped and len(day.skipped) < len(day.scheduled):
            parts = format_shifts(day.scheduled[number] for number in sorted(day.skipped))
            lines.append(("missed", f"You missed {day.name}, {parts}"))
        elif day.mode == "custom":
            lines.append(("extra", f"You worked {day.name}, {format_shifts(day.worked)}"))
    return lines


def generate_timesheet(
    template_pdf, employee, pay_period: int, pay_table, schedule_table, changes: Changes
) -> tuple[bytes, list[dict]]:
    """Fill in the PDF template. Returns the PDF, and what was drawn on the form."""

    schedule_table.add_missed_days(employee.name, set(changes.missed_days))
    schedule_table.add_missed_split_shifts(employee.name, changes.missed_split_shifts)
    schedule_table.add_extra_days(employee.name, changes.extra_days)

    first, last = split_name(employee.name)
    sheet = SheetWriter(
        str(template_pdf), last, first, int(pay_period), employee.emplid or "",
        pay_table=pay_table, schedule_table=schedule_table,
    )
    sheet.name = employee.name
    sheet.write_timesheet()
    start, _ = pay_table.get_pay_dict()[int(pay_period)]
    title = timesheet_file_name(employee.name, pay_period, start).removesuffix(".pdf")
    return sheet.to_bytes(title=title), sheet.marks()
