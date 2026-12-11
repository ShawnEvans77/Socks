"""Date maths for the pay period ledger, the days off calendar and the employee list.

Pure functions: dates go in as stored MM/DD/YYYY text and come out as plain
dicts for the templates, so none of this touches the database or a request.
"""

from __future__ import annotations

import datetime as dt
import re

from src.utils.database import DATE_FORMAT, time_minutes

MONTHS = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)
DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
FIRST_YEAR, LAST_YEAR = 1900, 2099
PERIOD_DAYS = 14


def to_date(value: str | None) -> dt.date | None:
    try:
        return dt.datetime.strptime((value or "").strip(), DATE_FORMAT).date()
    except ValueError:
        return None


def short_date(value: dt.date | None, reference_year: int | None = None) -> str:
    """"Nov 29", plus the year when it is not the reference year."""
    if value is None:
        return ""
    text = f"{value:%b} {value.day}"
    if reference_year is not None and value.year != reference_year:
        text += f", {value.year}"
    return text


def long_date(value: dt.date) -> str:
    """"Friday, November 27, 2026", spelled out for accessible names."""
    return f"{DAY_NAMES[value.weekday()]}, {MONTHS[value.month - 1]} {value.day}, {value.year}"


def parse_view_year(raw: str | None, fallback: int) -> int:
    """A year from a query string or form field; anything unusable gives the fallback."""
    raw = (raw or "").strip()
    if re.fullmatch(r"\d{4}", raw) and FIRST_YEAR <= int(raw) <= LAST_YEAR:
        return int(raw)
    return fallback


def clamp_year(year: int) -> int:
    return max(FIRST_YEAR, min(LAST_YEAR, year))


# Employees

def weekly_hours(schedule) -> str:
    """Total scheduled hours in one week, such as "34" or "12.5"."""
    minutes = 0
    for segments in schedule:
        for start, end in segments:
            try:
                minutes += time_minutes(end) - time_minutes(start)
            except Exception:  # a bad stored time must not break the list
                continue
    hours = round(minutes / 60, 2)
    return f"{hours:g}"


# Pay periods

def next_period_defaults(periods, first: int, last: int) -> dict[str, str]:
    """Prefill for the add form: next free number, start the day after the latest
    period ends, and due and pay dates at the same offsets the latest one used."""
    values = {"period": "", "start": "", "due": "", "pay": ""}
    used = {int(p.pay_period) for p in periods}
    dated = [(to_date(p.end_date), p) for p in periods]
    dated = [(end, p) for end, p in dated if end is not None]
    latest = max(dated, key=lambda pair: pair[0])[1] if dated else None

    candidate = first
    if latest is not None:
        candidate = int(latest.pay_period) + 1
        if candidate > last:
            candidate = first
    if candidate in used:
        candidate = next((n for n in range(first, last + 1) if n not in used), None)
    values["period"] = "" if candidate is None else str(candidate)

    if latest is not None:
        start = to_date(latest.start_date)
        end = to_date(latest.end_date)
        new_start = end + dt.timedelta(days=1)
        values["start"] = new_start.isoformat()
        for key, stored in (("due", latest.due_date), ("pay", latest.pay_date)):
            old = to_date(stored)
            if old is not None and start is not None:
                values[key] = (new_start + (old - start)).isoformat()
    return values


def period_end_text(start_iso: str) -> str:
    """"Ends Dec 25, 2026" for a browser date, or "" if it is not a date."""
    try:
        start = dt.date.fromisoformat((start_iso or "").strip())
    except ValueError:
        return ""
    end = start + dt.timedelta(days=PERIOD_DAYS - 1)
    return f"{short_date(end)}, {end.year}"


def ledger_groups(periods, current: int | None, today: dt.date) -> list[dict]:
    """Pay periods grouped by the year they start in, oldest first."""
    rows = []
    for period in periods:
        start, end = to_date(period.start_date), to_date(period.end_date)
        if start is None or end is None:
            continue
        year = start.year
        end_text = short_date(end, year)
        number = int(period.pay_period)
        rows.append({
            "number": period.pay_period,
            "start": start,
            "range": f"{short_date(start)} to {end_text}",
            "due": short_date(to_date(period.due_date), year),
            "pay": short_date(to_date(period.pay_date), year),
            "is_current": current is not None and number == current,
            "is_past": end < today,
        })
    rows.sort(key=lambda row: row["start"])
    groups: list[dict] = []
    for row in rows:
        year = row["start"].year
        if not groups or groups[-1]["year"] != year:
            groups.append({"year": year, "rows": []})
        groups[-1]["rows"].append(row)
    return groups


# Days off calendar

def build_year(year: int, days_off, periods, today: dt.date) -> list[dict]:
    """Twelve months of Sunday-first weeks. Each cell is None padding or a dict."""
    off = {d for d in (to_date(value) for value in days_off) if d is not None}
    starts = {}
    for period in periods:
        start = to_date(period.start_date)
        if start is not None:
            starts[start] = period.pay_period

    months = []
    for month in range(1, 13):
        first = dt.date(year, month, 1)
        count = (dt.date(year + (month == 12), month % 12 + 1, 1) - first).days
        lead = (first.weekday() + 1) % 7  # Monday=0, so Sunday-first needs +1
        cells = [None] * lead
        for day in range(1, count + 1):
            date = dt.date(year, month, day)
            cells.append({
                "date": date.strftime(DATE_FORMAT),
                "day": day,
                "id": date.strftime("%Y%m%d"),
                "label": long_date(date),
                "is_off": date in off,
                "is_today": date == today,
                "period_start": starts.get(date),
            })
        cells += [None] * (-len(cells) % 7)
        months.append({
            "name": MONTHS[month - 1],
            "number": month,
            "weeks": [cells[i:i + 7] for i in range(0, len(cells), 7)],
        })
    return months
