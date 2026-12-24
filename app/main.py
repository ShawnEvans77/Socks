import re
import threading

from src import services
from src.constants import guide
from src.objects.sheet_writer import warm_up
from src.utils import places
from src.utils.database import DatabaseError, NotFoundError
from src.utils.files import write_over

from . import console
from .work_days import WorkDaysFlow


QuitApp = console.QuitApp
BackApp = console.BackApp
_prompt = console.prompt
_yn = console.yes_no
_TOTAL_STEPS = 3


def _step_employee() -> tuple[str, str]:
    console.section(1, _TOTAL_STEPS, "Employee")

    while True:
        first = " ".join(_prompt("First name").split()).lower()
        last = " ".join(_prompt("Last name").split()).lower()
        full_name = f"{first} {last}"
        schedule_table = guide.Tables.schedule_table.value

        if not schedule_table.has_name(full_name):
            console.error(f"No employee named {first.title()} {last.title()} found.")
            add = "Choose 2 in the start menu" if places.PACKAGED else "Run py -m crud.crud"
            console.info(f"{add}, then 3 (New Employee), to add someone.")
            console.blank()
            continue

        display_name = console.color(full_name.strip().title(), console.Color.BOLD)
        console.success(f"Welcome, {display_name}!")
        if schedule_table.get_emplid(full_name):
            console.info("Using the EMPLID saved for this employee.")
            return first, last

        console.info("This employee needs an EMPLID saved before a timesheet can be made.")
        while True:
            emplid = _prompt("EMPLID (required)")
            try:
                schedule_table.set_emplid(full_name, emplid)
            except DatabaseError as exc:
                console.warn(str(exc))
                continue
            console.success("EMPLID saved to this employee's database record.")
            return first, last


def _step_pay_period() -> str:
    console.section(2, _TOTAL_STEPS, "Pay Period")
    pay_table = guide.Tables.pay_table.value

    if _yn("Auto-detect current pay period?"):
        pay_period = services.current_pay_period(pay_table)
        if pay_period is not None:
            start = pay_table.start_date_string(pay_period)
            end = pay_table.end_date_string(pay_period)
            period_label = console.color(
                pay_table.number(pay_period), console.Color.BOLD, console.Color.CYAN
            )
            date_range = console.color(f"{start}  →  {end}", console.Color.DIM)
            console.info(f"Detected pay period {period_label}  {date_range}")
            return pay_period
        console.warn("System time falls outside all known pay periods. Switching to manual entry.")
        console.blank()

    _show_periods(pay_table)
    while True:
        raw = _prompt("Pay period", hint="Its number, or any date in it such as 12/3")
        matches = _matching_periods(pay_table, raw)
        if len(matches) != 1:
            console.warn(
                "More than one pay period fits that. Type a date in it with the year, "
                f"such as {_with_year(matches[-1])}."
                if matches else f"{raw or 'That'} isn't in the pay periods listed above."
            )
            continue
        pay_period = matches[0]
        number = console.color(pay_table.number(pay_period), console.Color.BOLD)
        console.success(f"Pay period {number} selected.")
        return pay_period


def _show_periods(pay_table) -> None:
    for pay_period, (start, end) in sorted(pay_table.get_pay_dict().items()):
        dates = f"{start:%m/%d/%Y}  →  {end:%m/%d/%Y}"
        print(f"  {console.color(f'{pay_table.number(pay_period):>3}', console.Color.BOLD)}  "
              f"{console.color(dates, console.Color.DIM)}")
    console.blank()


def _with_year(pay_period: str) -> str:
    year, month, day = pay_period.split("-")
    return f"{month}/{day}/{year}"


def _matching_periods(pay_table, raw: str) -> list[str]:
    """The pay periods a typed number ("19") or date ("12/3", "12/3/2026") means."""

    periods = sorted(pay_table.get_pay_dict())
    if raw.isascii() and raw.isdigit():
        return [period for period in periods if pay_table.number(period) == int(raw)]
    typed = re.fullmatch(r"([0-9]{1,2})/([0-9]{1,2})(?:/([0-9]{4}))?", raw)
    if not typed:
        return []
    month, day, year = (int(part) if part else None for part in typed.groups())
    return [
        period for period in periods
        if any(
            (date.month, date.day) == (month, day) and year in (None, date.year)
            for date in pay_table.get_period_dates(period)
        )
    ]


def _step_work_days(first: str, last: str, pay_period: str) -> None:
    flow = WorkDaysFlow(
        schedule_table=guide.Tables.schedule_table.value,
        pay_table=guide.Tables.pay_table.value,
    )
    flow.run(first, last, pay_period)


def _generate(first: str, last: str, pay_period: str) -> str:
    console.blank()
    console.rule("═")
    print(f"  {console.color('Generating timesheet...', console.Color.BOLD, console.Color.WHITE)}")
    console.rule("═")
    console.blank()

    # Same steps as the web app, so both always make the same timesheet.
    schedule_table = guide.Tables.schedule_table.value
    pay_table = guide.Tables.pay_table.value
    name = f"{first} {last}"
    everyone = schedule_table.db.list_employees()
    employee = services.find_employee(everyone, name)
    if employee is None:
        raise NotFoundError(f"{name.strip().title()} isn't in Socks anymore.")
    changes = services.Changes(
        schedule_table.get_missed_days(name),
        schedule_table.get_missed_split_shifts(name),
        schedule_table.get_extra_days(name),
    )
    # The schedule the questions were about, even if it was changed since.
    days = services.build_days(pay_table, schedule_table.get(name), pay_period)

    file_name = services.timesheet_file_name(
        services.file_names(everyone)[employee.name],
        pay_table.number(pay_period), pay_table.get_pay_dict()[pay_period][0],
    )
    pdf, _ = services.generate_timesheet(
        places.template_pdf(), employee, pay_period, pay_table, schedule_table, changes, file_name
    )
    folder = places.timesheets()
    folder.mkdir(parents=True, exist_ok=True)
    write_over(folder / file_name, pdf)

    summary = services.summarize(days, changes)
    weeks = ", ".join(
        f"week {number}: {hours:g}" for number, hours in enumerate(summary.week_totals, start=1)
    )
    total = console.color(f"{summary.total:g} hours", console.Color.BOLD)
    console.success(f"{total}  ({weeks})")
    return file_name


def get_ready() -> None:
    """Load the PDF tools while the questions are being answered."""
    threading.Thread(target=warm_up, args=(str(places.template_pdf()),), daemon=True).start()


def main(in_menu: bool = False) -> bool:
    """Make one timesheet. True when the user quit instead of finishing.

    With ``in_menu``, going back from the first question returns to the start menu."""
    console.banner()
    step = 1
    first = last = None
    pay_period = None

    try:
        while True:
            try:
                if step == 1:
                    first, last = _step_employee()
                    step = 2
                elif step == 2:
                    pay_period = _step_pay_period()
                    step = 3
                else:
                    _step_work_days(first, last, pay_period)
                    try:
                        file_name = _generate(first, last, pay_period)
                    except OSError:
                        console.warn("The timesheet could not be saved. If it's open in another "
                                     "program, close it and try again.")
                        return False
                    except (DatabaseError, ValueError) as exc:
                        console.warn(f"The timesheet could not be made: {exc}")
                        fix = "from the start menu" if places.PACKAGED else "with py -m crud.crud"
                        console.info(f"Fix it {fix}, then try again.")
                        return False
                    saved_name = console.color(
                        file_name, console.Color.BOLD, console.Color.WHITE
                    )
                    console.success(f"Saved  →  {saved_name}")

                    pay_table = guide.Tables.pay_table.value
                    due_date = console.color(
                        pay_table.due_date_string(pay_period), console.Color.BOLD
                    )
                    pay_date = console.color(
                        pay_table.pay_date_string(pay_period), console.Color.BOLD
                    )
                    console.info(
                        f"Timesheet is due on {due_date}. You will be paid on {pay_date}."
                    )
                    console.rule()
                    thanks = console.color(
                        f"Thanks for using Socks, {first.title()}!",
                        console.Color.CYAN,
                        console.Color.BOLD,
                    )
                    print(f"  {thanks}")
                    console.rule()
                    console.blank()
                    return False
            except BackApp:
                if step > 1:
                    step -= 1
                elif in_menu:
                    return False
                else:
                    console.info("Already at the first step.")
    except QuitApp:
        console.blank()
        console.rule()
        print(console.color("  Goodbye! 🧦", console.Color.DIM))
        console.rule()
        console.blank()
    except KeyboardInterrupt:
        console.blank()
        console.rule()
        print(console.color("  Interrupted. Goodbye! 🧦", console.Color.DIM))
        console.rule()
        console.blank()
    return True


if __name__ == "__main__":
    get_ready()
    main()
