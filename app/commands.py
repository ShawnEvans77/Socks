"""Socks without the interface: one command in, a few lines out.

    SocksCmd make "shawn evans"
    SocksCmd make "shawn evans" --period 22 --missed 12/22 --hours 12/23=9-5
    SocksCmd employees | periods | timesheets
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys

from src import calendar_view, services
from src.constants.version import VERSION
from src.objects.pay_table import PayTable
from src.utils import places, times
from src.utils.database import DatabaseError, SocksDatabase, ValidationError


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="SocksCmd" if places.PACKAGED else "py -m app.menu",
        description="Makes Brooklyn College timesheets. With nothing after it, opens the full screen app.",
    )
    parser.add_argument("--version", action="version", version=f"Socks {VERSION}")
    commands = parser.add_subparsers(dest="command", metavar="command")
    make = commands.add_parser("make", help="make someone's timesheet")
    make.add_argument("name", nargs="+", help="who it is for")
    make.add_argument("--period", help="its number or a date in it, such as 12/3 (default: the current one)")
    make.add_argument("--missed", nargs="+", default=[], metavar="DATE", help="scheduled days that were missed")
    make.add_argument(
        "--hours", nargs="+", default=[], metavar="DATE=HOURS",
        help="days with other hours, such as 12/23=9-5 or 12/23=9-12,1-5")
    commands.add_parser("employees", help="list everyone")
    commands.add_parser("periods", help="list the pay periods")
    commands.add_parser("timesheets", help="list the saved PDFs")
    return parser


def _day(text: str, days: list[services.Day]) -> int:
    typed = re.fullmatch(r"([0-9]{1,2})/([0-9]{1,2})(?:/([0-9]{4}))?", text)
    if typed:
        month, day, year = (int(part) if part else None for part in typed.groups())
        for each in days:
            if (each.date.month, each.date.day) == (month, day) and year in (None, each.date.year):
                return each.index
    raise ValidationError(f"{text} isn't a date in this pay period.")


def _answers(days: list[services.Day], missed: list[str], hours: list[str]) -> list[dict]:
    answers = [{"day": _day(date, days), "kind": "missed"} for date in missed]
    for each in hours:
        date, _, typed = each.partition("=")
        try:
            shifts = times.read_shifts(typed)
            fields = [time for shift in shifts for time in shift]
        except ValueError as exc:
            raise ValidationError(f"{date}: {exc}") from exc
        if len(fields) > 4:
            raise ValidationError(f"{date}: A day can have at most two shifts.")
        answers.append({"day": _day(date, days), "kind": "custom", "times": fields + [""] * (4 - len(fields))})
    return answers


def _make(options, db: SocksDatabase, pay_table: PayTable) -> None:
    employee = services.find_employee(db.list_employees(), " ".join(options.name))
    if employee is None:
        raise ValidationError(f"{' '.join(options.name)} isn't in Socks.")
    if not employee.emplid:
        raise ValidationError(f"{employee.name} needs an EMPLID first. Open Socks to add it.")

    today = dt.date.today()
    if options.period:
        choices = services.period_choices(pay_table, today)
        if options.period.isascii() and options.period.isdigit():
            found = [choice for choice in choices if choice["number"] == int(options.period)]
        else:
            found = services.matching_periods(options.period, choices)
        if len(found) != 1:
            raise ValidationError(
                f"{options.period} fits more than one pay period." if found
                else f"There is no pay period {options.period}.")
        number = found[0]["number"]
    else:
        number = services.current_pay_period(pay_table, today)
        if number is None:
            raise ValidationError("Today isn't in a saved pay period. Choose one with --period.")

    days = services.build_days(pay_table, employee.schedule, number)
    changes = services.apply_answers(days, _answers(days, options.missed, options.hours))
    if wrong := [f"{day.name}: {day.error}" for day in days if day.error]:
        raise ValidationError("\n".join(wrong))
    made = services.make_timesheet(
        db, pay_table, employee, number, days, changes, places.template_pdf(), places.timesheets())

    period = services.period_view(pay_table, number, today)
    weeks = " and ".join(f"{hours:g}" for hours in made.summary.week_totals)
    print(f"{employee.name}, pay period {number}, {period['range']}")
    print(f"{made.summary.total:g} hours ({weeks})")
    print(f"Due {period['due']}. Payday {calendar_view.day_date(pay_table.pay_date_string(number))}.")
    print(made.path)


def run(arguments: list[str]) -> int:
    """Run one command. 0 when it worked, 1 when Socks says why not."""
    parser = _parser()
    options = parser.parse_args(arguments)
    if options.command is None:
        parser.print_help()
        return 2
    try:
        db = SocksDatabase()
        db.ensure_schema()
        pay_table = PayTable(db, ensure_schema=False)
        if options.command == "make":
            _make(options, db, pay_table)
        elif options.command == "employees":
            for employee in db.list_employees():
                print(employee.name)
        elif options.command == "periods":
            for period in services.period_choices(pay_table, dt.date.today()):
                print(f"{period['number']:>2}  {period['range']}{'  now' if period['now'] else ''}")
        else:
            for path, _ in services.saved_timesheets(places.timesheets()):
                print(path)
    except (DatabaseError, services.SaveError, ValueError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0
