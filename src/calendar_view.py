"""Date maths for pay periods, shared by the web and terminal apps.

Pure functions: dates go in as stored MM/DD/YYYY text and come out as plain
values for JSON, so none of this touches the database or a request.
"""

from __future__ import annotations

import datetime as dt

from .utils.database import DATE_FORMAT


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


def date_range(start: dt.date, end: dt.date, this_year: int) -> str:
    """"Nov 29 to Dec 12", with years only where they are needed."""
    start_text = short_date(start, start.year if start.year == end.year else this_year)
    return f"{start_text} to {short_date(end, this_year)}"


def day_date(value: str, known_year: int | None = None) -> str:
    """"Mon, Dec 14" from a stored date, with the year when it isn't the known one (this year)."""
    date = to_date(value)
    if date is None:
        return value
    return f"{date:%a}, {short_date(date, known_year or dt.date.today().year)}"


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


def period_rows(periods, current: int | None) -> list[dict]:
    """Pay periods for the list and its edit form, oldest first."""
    rows = []
    for period in periods:
        start, end = to_date(period.start_date), to_date(period.end_date)
        if start is None or end is None:
            continue
        due, pay = to_date(period.due_date), to_date(period.pay_date)
        rows.append({
            "number": period.pay_period,
            "end": end.isoformat(),
            "isCurrent": current is not None and int(period.pay_period) == current,
            "values": {
                "start": start.isoformat(),
                "due": due.isoformat() if due else "",
                "pay": pay.isoformat() if pay else "",
            },
        })
    return sorted(rows, key=lambda row: row["values"]["start"])
