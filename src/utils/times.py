"""Reading the times people type, the same way the web app does.

Keep this in step with ``frontend/src/time.ts``: both must read "9" to "5" as
9 AM to 5 PM. Everything read here is still checked by ``normalize_shift_segments``.
"""

import re
from dataclasses import dataclass

NOON = 12 * 60
FORMAT = "Times are written like 2 PM or 9:30 AM."


def not_a_time(text: str, label: str = "") -> str:
    """'Start time “soon” isn't a time. Times are written like 2 PM or 9:30 AM.'"""

    text = " ".join(str(text).split())
    shown = f"{text[:11]}…" if len(text) > 12 else text
    return f"{label} “{shown}” isn't a time. {FORMAT}".lstrip()


def spoken_time(value: str) -> str:
    """A stored time the way people write it: "2:15PM" as "2:15 PM"."""

    return re.sub(r"\s*([AP]M)$", r" \1", value.strip().upper())


_TYPED = re.compile(r"([0-9]{1,2})(?:[:.]?([0-5][0-9]))? ?(?:([ap])\.?(?:m\.?)?)?")


@dataclass(frozen=True)
class ReadTime:
    hour: int
    minutes: int  # after midnight; the morning reading when AM or PM is a guess
    sure: bool


def read_time(text: str) -> ReadTime | None:
    """Read "9", "930", "2:15p", "14:00" or "noon"."""

    typed = " ".join(text.lower().split())
    if typed == "noon":
        return ReadTime(12, NOON, True)
    match = _TYPED.fullmatch(typed)
    if not match:
        return None
    hour_text, past_text, half = match.groups()
    hour, past = int(hour_text), int(past_text or 0)
    if hour > 23 or (hour == 0 and not past_text) or (half and not 1 <= hour <= 12):
        return None
    morning = hour % 12 * 60 + past
    if half:
        return ReadTime(hour, morning + (NOON if half == "p" else 0), True)
    # 14:00 and 09:00 are clock times with nothing to guess.
    if hour == 0 or hour > 12 or (hour_text[0] == "0" and past_text):
        return ReadTime(hour, hour * 60 + past, True)
    return ReadTime(hour, morning, False)


def read_shift(start_text: str, end_text: str) -> tuple[str, str]:
    """Turn two typed times into stored ones: "9" and "5" into "9AM" and "5PM".

    A start from 7 to 11 is in the morning. The end is the first match after it.
    """

    start, end = read_time(start_text), read_time(end_text)
    if start is None:
        raise ValueError(not_a_time(start_text, "Start time"))
    if end is None:
        raise ValueError(not_a_time(end_text, "End time"))
    begin, finish = start.minutes, end.minutes
    if not start.sure and (start.hour < 7 or start.hour == 12):
        # "6" to "2 PM" only works as a morning start.
        if not (end.sure and begin < finish < begin + NOON):
            begin += NOON
    if not end.sure and finish <= begin:
        finish += NOON
    return _stored(begin), _stored(finish)


SHIFTS_FORMAT = "Hours are written like 9 to 5, or 9 to 12, 1 to 5."


def read_shifts(text: str) -> list[tuple[str, str]]:
    """A whole day typed on one line: "9-5" or "9 to 12, 1 to 5". Blank is no shifts."""

    if not text.strip():
        return []
    shifts = []
    for part in re.split(r",|;|and|then", text.casefold()):
        ends = [end.strip() for end in re.split(r"-|\u2013|to", part)]
        if len(ends) != 2 or not all(ends):
            raise ValueError(SHIFTS_FORMAT)
        shifts.append(read_shift(*ends))
    return shifts


def _stored(minutes: int) -> str:
    hour, past = divmod(minutes, 60)
    return f"{hour % 12 or 12}{f':{past:02}' if past else ''}{'AM' if hour < 12 else 'PM'}"
