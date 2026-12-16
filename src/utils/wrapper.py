import datetime as dt
from pathlib import Path

from web import calendar_view, services

from ..constants import guide
from ..constants.payroll import DEFAULT_PAY_RATE
from ..constants import schedule as schedule_rules
from . import places, times
from .terminal import Color, color as c, pad
from .database import (
    DatabaseError,
    SocksDatabase,
    ValidationError,
    parse_date,
    parse_department,
    parse_dept_number,
    parse_extension,
    parse_pay_rate,
    parse_emplid,
    parse_pay_period,
    parse_year,
    normalize_shift_segments,
    read_starter,
    starter_database_path,
)

WEEKDAYS = schedule_rules.WEEKDAYS


# ─── Control-Flow Exceptions ──────────────────────────────────────────────────

class GoBack(Exception):
    """Raised when the user types 'b' to cancel the current operation."""

class QuitApp(Exception):
    """Raised when the user types 'exit()' to quit from any prompt."""


# ─── Wrapper ──────────────────────────────────────────────────────────────────

class Wrapper:
    """Terminal CRUD wrapper for payroll data and employee schedules."""

    def __init__(self):
        self.db = SocksDatabase()
        self.db.ensure_schema()

    @staticmethod
    def _normalized_name(name: str) -> str:
        return " ".join(name.split()).casefold()

    @classmethod
    def _find_employee(cls, employees, name: str):
        normalized_name = cls._normalized_name(name)
        return next(
            (employee for employee in employees
             if cls._normalized_name(employee.name) == normalized_name),
            None,
        )

    # ── CREATE ────────────────────────────────────────────────────────────────

    def create_pay_period(self):
        self._header("Pay Period Creation", "CREATE")
        try:
            upcoming = calendar_view.next_period_defaults(
                self.db.list_pay_periods(),
                guide.PeriodLength.first_period.value, guide.PeriodLength.last_period.value,
            )
            start, due, pay = (
                services.date_from_input(upcoming[key]) if upcoming[key] else ""
                for key in ("start", "due", "pay")
            )
            pay_period = Wrapper.fetch_period("Pay period to add", upcoming["period"])
            start_str = Wrapper.fetch_date("Start date for this pay period", start)
            # The usual due and pay dates only fit the usual start date.
            if start_str != start:
                due = pay = ""
            due_date = Wrapper.fetch_date("Timesheet due in payroll", due)
            pay_date = Wrapper.fetch_date("Pay date", pay)
            self.db.create_pay_period(pay_period, start_str, due_date, pay_date)
            self._success(f"Pay period {pay_period} added.")

        except GoBack:
            self._cancelled()
        except DatabaseError as exc:
            self._error(str(exc))
        finally:
            self._footer()

    def create_invalid_date(self):
        self._header("Invalid Date Creation", "CREATE")
        try:
            date_str = Wrapper.fetch_date("Invalid date to add")
            self.db.create_invalid_date(date_str)
            self._success(f"Invalid date {date_str} added.")

        except GoBack:
            self._cancelled()
        except DatabaseError as exc:
            self._error(str(exc))
        finally:
            self._footer()

    def create_employee(self):
        self._header("Employee Creation", "CREATE")
        try:
            employees = self.db.list_employees()
            name = self._fetch_name(employees)
            emplid = self._fetch_emplid("EMPLID", employees)

            pay_rate = Wrapper.fetch_pay_rate("Hourly pay rate", DEFAULT_PAY_RATE)
            usual = services.department_defaults(employees)
            department = Wrapper._fetch_parsed("Department", parse_department, usual["department"])
            dept_number = Wrapper._fetch_parsed("Dept number", parse_dept_number, usual["dept_number"])
            extension = Wrapper._fetch_parsed("Extension", parse_extension, usual["extension"])

            print("\n    Build the weekly schedule, Sunday through Saturday.")
            schedule = []
            for index, weekday in enumerate(WEEKDAYS, start=1):
                print(f"\n    {weekday} ({index} of 7)")
                schedule.append(Wrapper._prompt_day_schedule(weekday))

            while True:
                Wrapper._print_schedule_summary(name, schedule)
                choice = Wrapper._prompt(
                    "Save employee or revise a weekday",
                    hint="Save, or revise: Sun, Mon, Tue, Wed, Thu, Fri, Sat; b cancels",
                )
                normalized_choice = " ".join(choice.split()).casefold()
                if normalized_choice == "b":
                    raise GoBack
                if normalized_choice == "save":
                    break

                weekdays = schedule_rules.weekday_aliases()
                weekday_index = weekdays.get(normalized_choice)
                if weekday_index is None:
                    self._warn("Enter Save or a weekday name/abbreviation shown above.")
                    continue

                weekday = WEEKDAYS[weekday_index]
                print(f"\n    Revising {weekday}.")
                schedule[weekday_index] = Wrapper._prompt_day_schedule(weekday)

            employee = self.db.create_employee(
                name, schedule, emplid, pay_rate, department, dept_number, extension
            )
            cache = guide.Tables.schedule_table.value
            cache.add_employee(employee)
            self._success(
                f"Employee {employee.name} added with EMPLID {employee.emplid}, "
                f"{employee.department} {employee.dept_number} and pay rate ${employee.pay_rate}/hr."
            )

        except GoBack:
            self._cancelled()
        except DatabaseError as exc:
            self._error(str(exc))
        finally:
            self._footer()

    def _fetch_name(self, others) -> str:
        while True:
            first = Wrapper._prompt("First name")
            if first.lower() == "b":
                raise GoBack
            last = Wrapper._prompt("Last name")
            if last.lower() == "b":
                raise GoBack
            if not first.strip() or not last.strip():
                self._warn("Enter both a first and last name.")
                continue

            name = " ".join(f"{first.strip()} {last.strip()}".split())
            if self._find_employee(others, name):
                self._warn(f"An employee named {name} already exists.")
                continue
            return name

    def _fetch_emplid(self, prompt: str, others) -> str:
        while True:
            raw = Wrapper._prompt(prompt, hint="Required; digits only")
            if raw.lower() == "b":
                raise GoBack
            try:
                emplid = parse_emplid(raw)
            except ValidationError as exc:
                self._warn(str(exc))
                continue
            if any(employee.emplid == emplid for employee in others):
                self._warn(f"EMPLID {emplid} is already assigned to another employee.")
                continue
            return emplid

    @staticmethod
    def _prompt_day_schedule(weekday: str) -> list[list[str]]:
        if not Wrapper._yes_no(f"Does this employee work {weekday}?"):
            return []

        while True:
            segments = [Wrapper.fetch_shift("First")]
            if Wrapper._yes_no("Add a second interval?"):
                segments.append(Wrapper.fetch_shift("Second"))

            try:
                return [list(segment) for segment in normalize_shift_segments(segments)]
            except ValidationError as exc:
                Wrapper._warn(str(exc))
                Wrapper._warn(f"Re-enter {weekday}'s intervals.")

    @staticmethod
    def _print_schedule_summary(name: str, schedule) -> None:
        print(f"\n  Weekly schedule for {name}")
        for weekday, segments in zip(WEEKDAYS, schedule):
            shift = ", then ".join(f"{start} - {end}" for start, end in segments) or "Off"
            print(f"    {pad(weekday, 10)} {shift}")

    # ── READ ──────────────────────────────────────────────────────────────────

    def read_pay_period_start_end(self):
        rows = self.db.list_pay_periods()

        h_period = c(" Period ", Color.BOLD)
        h_start  = c(" Start Date ", Color.BOLD)
        h_end    = c(" End Date   ", Color.BOLD)
        h_due    = c(" Due Date    ", Color.BOLD)
        h_pay    = c(" Pay Date    ", Color.BOLD)

        border = c("  ┌──────────┬─────────────┬─────────────┬─────────────┬─────────────┐", Color.DIM)
        mid    = c("  ├──────────┼─────────────┼─────────────┼─────────────┼─────────────┤", Color.DIM)
        foot   = c("  └──────────┴─────────────┴─────────────┴─────────────┴─────────────┘", Color.DIM)
        sep    = c("│", Color.DIM)

        print()
        print(c("  Pay Period Schedule", Color.BOLD + Color.CYAN))
        print(border)
        print(
            f"  {sep}{pad(h_period,10)}{sep}{pad(h_start,13)}{sep}"
            f"{pad(h_end,13)}{sep}{pad(h_due,13)}{sep}{pad(h_pay,13)}{sep}"
        )
        print(mid)

        for row in rows:
            period_s = f" {int(row.pay_period):<8d}"
            start_s  = f" {row.start_date:<11}"
            end_s    = f" {row.end_date:<11}"
            due_s    = f" {row.due_date:<11}"
            pay_s    = f" {row.pay_date:<11}"
            print(f"  {sep}{period_s} {sep}{start_s} {sep}{end_s} {sep}{due_s} {sep}{pay_s} {sep}")

        print(foot)
        print()

    def read_invalid_dates(self):
        rows = self.db.list_invalid_dates()

        border = c("  ┌─────────────┐", Color.DIM)
        mid    = c("  ├─────────────┤", Color.DIM)
        foot   = c("  └─────────────┘", Color.DIM)
        sep    = c("│", Color.DIM)

        print()
        print(c("  Invalid Dates", Color.BOLD + Color.CYAN))
        print(border)
        print(f"  {sep}{pad(c(' Date', Color.BOLD), 13)}{sep}")
        print(mid)

        for row in rows:
            print(f"  {sep} {row:<11} {sep}")

        print(foot)
        print()

    def read_employee_names_and_emplids(self):
        employees = self.db.list_employees()
        if not employees:
            print(c("\n  No employee records.\n", Color.DIM))
            return

        name_width = max(len("Employee"), *(len(employee.name) for employee in employees))
        id_width = max(
            len("EMPLID"), *(len(employee.emplid or "NOT SET") for employee in employees)
        )
        dept_width = max(len("Department"), *(len(employee.department) for employee in employees))
        number_width = max(len("Dept #"), *(len(employee.dept_number) for employee in employees))
        ext_width = max(len("Ext"), *(len(employee.extension) for employee in employees))
        rate_width = max(len("Rate"), *(len(f"${employee.pay_rate}") for employee in employees))
        widths = (name_width, id_width, dept_width, number_width, ext_width, rate_width)

        def line(left: str, join: str, right: str) -> str:
            return f"  {left}" + join.join("─" * (width + 2) for width in widths) + right

        border = line("┌", "┬", "┐")
        middle = line("├", "┼", "┤")
        footer = line("└", "┴", "┘")

        print()
        print(c("  Employees", Color.BOLD + Color.CYAN))
        print(c(border, Color.DIM))
        print(
            f"  │ {pad(c('Employee', Color.BOLD), name_width)} │ "
            f"{pad(c('EMPLID', Color.BOLD), id_width)} │ "
            f"{pad(c('Department', Color.BOLD), dept_width)} │ "
            f"{pad(c('Dept #', Color.BOLD), number_width)} │ "
            f"{pad(c('Ext', Color.BOLD), ext_width)} │ "
            f"{pad(c('Rate', Color.BOLD), rate_width)} │"
        )
        print(c(middle, Color.DIM))
        for employee in employees:
            emplid = employee.emplid or "NOT SET"
            print(
                f"  │ {pad(employee.name, name_width)} │ {pad(emplid, id_width)} │ "
                f"{pad(employee.department, dept_width)} │ "
                f"{pad(employee.dept_number, number_width)} │ "
                f"{pad(employee.extension, ext_width)} │ "
                f"{pad(f'${employee.pay_rate}', rate_width)} │"
            )
        print(c(footer, Color.DIM))
        print()

    def read_employee_schedules(self):
        employees = self.db.list_employees()
        if not employees:
            print(c("\n  No employee schedules.\n", Color.DIM))
            return

        print()
        print(c("  Employee Schedules", Color.BOLD + Color.CYAN))
        for employee in employees:
            emplid = employee.emplid or "NOT SET"
            details = (
                f"EMPLID: {emplid} | {employee.department} {employee.dept_number}, "
                f"ext. {employee.extension} | Rate: ${employee.pay_rate}/hr"
            )
            print(f"\n  {c(employee.name, Color.BOLD)}  {c(details, Color.DIM)}")
            for weekday, segments in zip(WEEKDAYS, employee.schedule):
                shift = ", then ".join(
                    f"{start} - {end}" for start, end in segments
                ) or "Off"
                print(f"    {pad(weekday, 10)} {shift}")
        print()

    # ── UPDATE ────────────────────────────────────────────────────────────────

    def update_pay_period(self):
        self._header("Pay Period Update", "UPDATE")
        try:
            pay_period = Wrapper.fetch_period("Pay period to update")
            saved = next(
                (row for row in self.db.list_pay_periods() if int(row.pay_period) == int(pay_period)),
                None,
            )
            if saved is None:
                self._error(f"Pay period {pay_period} does not exist.")
                return
            start_str = Wrapper.fetch_date(
                f"New start date for pay period {pay_period}", saved.start_date
            )
            due_date = Wrapper.fetch_date("New timesheet due date", saved.due_date)
            pay_date = Wrapper.fetch_date("New pay date", saved.pay_date)
            self.db.update_pay_period(pay_period, start_str, due_date, pay_date)
            self._success(f"Pay period {pay_period} updated.")

        except GoBack:
            self._cancelled()
        except DatabaseError as exc:
            self._error(str(exc))
        finally:
            self._footer()

    def update_invalid_date(self):
        self._header("Invalid Date Update", "UPDATE")
        try:
            date_str = Wrapper.fetch_date("Date to change")
            new_str_in = Wrapper.fetch_date(f"Replacement for {c(date_str, Color.YELLOW)}")
            self.db.update_invalid_date(date_str, new_str_in)
            self._success(f"Updated: {date_str} {c('→', Color.DIM)} {new_str_in}")

        except GoBack:
            self._cancelled()
        except DatabaseError as exc:
            self._error(str(exc))
        finally:
            self._footer()

    def update_employee_schedule(self):
        self._header("Employee Schedule Update", "UPDATE")
        try:
            employees = self.db.list_employees()
            if not employees:
                self._error("No employee records are available.")
                return

            employee = self._select_employee(employees)

            print("\n    Valid weekdays: " + ", ".join(
                f"{day} ({day[:3]})" for day in WEEKDAYS
            ) + ".")
            weekday = Wrapper.fetch_weekday("Weekday to update")
            weekday_name = WEEKDAYS[weekday]
            current = employee.schedule[weekday]
            current_text = ", then ".join(
                f"{start} - {end}" for start, end in current
            ) or "Off"
            print(f"\n    Weekday selected: {weekday_name}.")
            print(f"    Current recurring {weekday_name} schedule: {current_text}")
            print(f"    This change applies to every {weekday_name} for this employee.")

            split = Wrapper._yes_no(f"Two shifts on {weekday_name}?")
            while True:
                shift = Wrapper.fetch_shift("First", allow_off=True)
                segments = [] if shift is None else [shift]
                if segments and split:
                    segments.append(Wrapper.fetch_shift("Second"))

                try:
                    segments = self.db.set_employee_schedule(employee.name, weekday, segments)
                    break
                except ValidationError as exc:
                    self._warn(str(exc))
                    self._warn("Please re-enter the intervals for this weekday.")

            cache = guide.Tables.schedule_table.value
            if cache.has_name(employee.name):
                cache.schedule_dict[employee.name.lower()][weekday] = [
                    list(segment) for segment in segments
                ]

            updated = ", then ".join(
                f"{start} - {end}" for start, end in segments
            ) or "Off"
            self._success(f"{weekday_name} schedule updated: {updated}.")

        except GoBack:
            self._cancelled()
        except DatabaseError as exc:
            self._error(str(exc))
        finally:
            self._footer()

    def update_employee_pay_rate(self):
        self._header("Employee Pay Rate Update", "UPDATE")
        try:
            employees = self.db.list_employees()
            if not employees:
                self._error("No employee records are available.")
                return

            employee = self._select_employee(employees)
            print(f"    Current pay rate: ${employee.pay_rate}/hr")
            pay_rate = Wrapper.fetch_pay_rate("New hourly pay rate")
            cache = guide.Tables.schedule_table.value
            if cache.has_name(employee.name):
                pay_rate = cache.set_pay_rate(employee.name, pay_rate)
            else:
                pay_rate = self.db.set_employee_pay_rate(employee.name, pay_rate)
            self._success(f"{employee.name}'s pay rate is now ${pay_rate}/hr.")
        except GoBack:
            self._cancelled()
        except DatabaseError as exc:
            self._error(str(exc))
        finally:
            self._footer()

    def update_employee_emplid(self):
        self._header("Employee EMPLID Update", "UPDATE")
        try:
            employees = self.db.list_employees()
            if not employees:
                self._error("No employee records are available.")
                return

            employee = self._select_employee(employees)
            emplid = self._fetch_emplid(
                "New EMPLID", [other for other in employees if other is not employee]
            )
            cache = guide.Tables.schedule_table.value
            if cache.has_name(employee.name):
                cache.set_emplid(employee.name, emplid)
            else:
                self.db.set_employee_emplid(employee.name, emplid)
            self._success(f"{employee.name}'s EMPLID is now {emplid}.")
        except GoBack:
            self._cancelled()
        except DatabaseError as exc:
            self._error(str(exc))
        finally:
            self._footer()

    def update_employee_department(self):
        self._update_department_detail("department", "department", parse_department)

    def update_employee_dept_number(self):
        self._update_department_detail("dept number", "dept_number", parse_dept_number)

    def update_employee_extension(self):
        self._update_department_detail("extension", "extension", parse_extension)

    def _update_department_detail(self, label: str, detail: str, parse):
        self._header(f"Employee {label.title()} Update", "UPDATE")
        try:
            employees = self.db.list_employees()
            if not employees:
                self._error("No employee records are available.")
                return

            employee = self._select_employee(employees)
            value = Wrapper._fetch_parsed(f"New {label}", parse, getattr(employee, detail))
            cache = guide.Tables.schedule_table.value
            if cache.has_name(employee.name):
                value = getattr(cache, f"set_{detail}")(employee.name, value)
            else:
                value = getattr(self.db, f"set_employee_{detail}")(employee.name, value)
            self._success(f"{employee.name}'s {label} is now {value}.")
        except GoBack:
            self._cancelled()
        except DatabaseError as exc:
            self._error(str(exc))
        finally:
            self._footer()

    def rename_employee(self):
        self._header("Employee Rename", "UPDATE")
        try:
            employees = self.db.list_employees()
            if not employees:
                self._error("No employee records are available.")
                return

            employee = self._select_employee(employees)
            name = self._fetch_name([other for other in employees if other is not employee])
            name = self.db.rename_employee(employee.name, name)
            cache = guide.Tables.schedule_table.value
            cache.remove_employee(employee.name)
            cache.add_employee(self._find_employee(self.db.list_employees(), name))
            self._success(f"{employee.name} is now {name}.")
        except GoBack:
            self._cancelled()
        except DatabaseError as exc:
            self._error(str(exc))
        finally:
            self._footer()

    def _select_employee(self, employees):
        self.read_employee_names_and_emplids()
        while True:
            raw = Wrapper._prompt(
                "Employee name", hint="First and last name; capitalization does not matter"
            )
            if raw.lower() == "b":
                raise GoBack
            employee = self._find_employee(employees, raw)
            if employee is not None:
                return employee
            self._warn("Enter an employee's first and last name as shown in the table.")

    # ── DELETE ────────────────────────────────────────────────────────────────

    def delete_pay_period(self):
        self._header("Pay Period Deletion", "DELETE")
        try:
            if Wrapper._confirm("Remove all pay periods fully inside a specific year?"):
                year = Wrapper.fetch_year("Year to delete")
                count = self.db.count_pay_periods_in_year(year)

                if count == 0:
                    self._error(f"No pay periods found fully inside {year}.")
                    return

                if Wrapper._confirm(
                    f"Permanently delete {count} pay period(s) fully inside {c(year, Color.YELLOW)}?"
                ):
                    self.db.delete_pay_periods_in_year(year)
                    self._success(f"Deleted {count} pay period(s) fully inside {year}.")
                else:
                    self._cancelled()
                return

            pay_period = Wrapper.fetch_period("Pay period to delete")

            if Wrapper._confirm(f"Permanently delete pay period {c(pay_period, Color.YELLOW)}?"):
                self.db.delete_pay_period(pay_period)
                self._success(f"Pay period {pay_period} deleted.")
            else:
                self._cancelled()

        except GoBack:
            self._cancelled()
        except DatabaseError as exc:
            self._error(str(exc))
        finally:
            self._footer()

    def delete_invalid_date(self):
        self._header("Invalid Date Deletion", "DELETE")
        try:
            if Wrapper._confirm("Remove all invalid dates for a specific year?"):
                year = Wrapper.fetch_year("Year to delete")
                count = self.db.count_invalid_dates_in_year(year)

                if count == 0:
                    self._error(f"No invalid dates found for {year}.")
                    return

                if Wrapper._confirm(
                    f"Permanently delete {count} invalid date(s) from {c(year, Color.YELLOW)}?"
                ):
                    self.db.delete_invalid_dates_in_year(year)
                    self._success(f"Deleted {count} invalid date(s) from {year}.")
                else:
                    self._cancelled()
                return

            date_str = Wrapper.fetch_date("Invalid date to delete")

            if Wrapper._confirm(f"Permanently delete invalid date {c(date_str, Color.YELLOW)}?"):
                self.db.delete_invalid_date(date_str)
                self._success(f"Invalid date {date_str} deleted.")
            else:
                self._cancelled()

        except GoBack:
            self._cancelled()
        except DatabaseError as exc:
            self._error(str(exc))
        finally:
            self._footer()

    def delete_employee(self):
        self._header("Employee Deletion", "DELETE")
        try:
            employees = self.db.list_employees()
            if not employees:
                self._error("No employee records are available.")
                return

            employee = self._select_employee(employees)
            if Wrapper._confirm(f"Permanently delete {c(employee.name, Color.YELLOW)}?"):
                self.db.delete_employee(employee.name)
                guide.Tables.schedule_table.value.remove_employee(employee.name)
                self._success(f"{employee.name} deleted.")
            else:
                self._cancelled()
        except GoBack:
            self._cancelled()
        except DatabaseError as exc:
            self._error(str(exc))
        finally:
            self._footer()

    # ── RESTORE ───────────────────────────────────────────────────────────────

    def restore_pay_periods(self):
        backup = read_starter(starter_database_path(), SocksDatabase.list_pay_periods)
        self._restore(
            "Pay Period", self.db.missing_pay_periods(backup), self.db.restore_pay_periods,
            lambda row: f"#{row.pay_period}  {row.start_date} to {row.end_date}",
        )

    def restore_invalid_dates(self):
        backup = read_starter(starter_database_path(), SocksDatabase.list_invalid_dates)
        self._restore(
            "Invalid Date", self.db.missing_invalid_dates(backup),
            self.db.restore_invalid_dates, str,
        )

    def _restore(self, thing: str, missing, restore, describe):
        """Put back missing standard rows. Anything already saved is left alone."""
        self._header(f"{thing} Restore", "RESTORE")
        try:
            if not missing:
                print(f"    No standard {thing.lower()}s are missing.")
                return
            for row in missing:
                print(f"    {describe(row)}")
            if Wrapper._confirm(f"Restore {len(missing)} missing {thing.lower()}(s)?"):
                self._success(f"Restored {len(restore(missing))} {thing.lower()}(s).")
            else:
                self._cancelled()
        except GoBack:
            self._cancelled()
        except DatabaseError as exc:
            self._error(str(exc))
        finally:
            self._footer()

    # ── TIMESHEETS ────────────────────────────────────────────────────────────

    @staticmethod
    def _saved_timesheets() -> list[Path]:
        """Saved PDFs, newest first."""
        files = [path for path in places.timesheets().glob("*.pdf") if path.is_file()]
        return sorted(files, key=lambda path: path.stat().st_mtime, reverse=True)

    def read_timesheets(self):
        self._show_timesheets(self._saved_timesheets())

    @staticmethod
    def _show_timesheets(files) -> None:
        print(c("\n  Saved Timesheets", Color.BOLD + Color.CYAN))
        for number, path in enumerate(files, start=1):
            saved = dt.datetime.fromtimestamp(path.stat().st_mtime)
            print(f"  {number:>3}  {path}  {c(f'saved {saved:%m/%d/%Y}', Color.DIM)}")
        if not files:
            print(c("  No saved timesheets.", Color.DIM))
        print()

    def delete_timesheet(self):
        self._header("Saved Timesheet Deletion", "DELETE")
        try:
            files = self._saved_timesheets()
            self._show_timesheets(files)
            if not files:
                return
            while True:
                raw = Wrapper._prompt("Number to delete", hint=f"1–{len(files)}")
                if raw.lower() == "b":
                    raise GoBack
                if raw.isascii() and raw.isdigit() and 1 <= int(raw) <= len(files):
                    break
                self._warn("Enter one of the numbers listed above.")
            path = files[int(raw) - 1]
            if Wrapper._confirm(f"Permanently delete {c(path.name, Color.YELLOW)}?"):
                path.unlink()
                self._success(f"{path.name} deleted.")
            else:
                self._cancelled()
        except GoBack:
            self._cancelled()
        except OSError:
            self._error("Couldn't delete it. If it's open in another program, close it and try again.")
        finally:
            self._footer()

    # ─── Static Input Helpers ─────────────────────────────────────────────────

    @staticmethod
    def fetch_period(prompt: str, default: str = "") -> str:
        """Prompt for a configured pay period. Raises GoBack or QuitApp on escape."""
        first = guide.PeriodLength.first_period.value
        last  = guide.PeriodLength.last_period.value

        while True:
            raw = Wrapper._prompt(prompt, hint=f"{first}–{last}", default=default)
            command = raw.lower()

            if command == "b":
                raise GoBack
            try:
                return parse_pay_period(raw, first, last)
            except ValidationError as exc:
                Wrapper._warn(str(exc))
                continue

    @staticmethod
    def fetch_date(prompt: str, default: str = "") -> str:
        """Prompt for a date in MM/DD/YYYY format. Raises GoBack or QuitApp on escape."""
        while True:
            raw = Wrapper._prompt(prompt, hint="MM/DD/YYYY", default=default)

            if raw.lower() == "b":
                raise GoBack
            try:
                return parse_date(raw)
            except ValidationError as exc:
                Wrapper._warn(str(exc))
                continue

    @staticmethod
    def fetch_weekday(prompt: str) -> int:
        """Prompt for a weekday, accepting full names or 3-letter forms."""
        aliases = schedule_rules.weekday_aliases()
        while True:
            raw = Wrapper._prompt(prompt, hint="Full weekday name or 3-letter abbreviation")
            if raw.lower() == "b":
                raise GoBack
            weekday = aliases.get(raw.casefold())
            if weekday is not None:
                return weekday
            Wrapper._warn("Enter a weekday such as Monday or Mon.")

    @staticmethod
    def fetch_shift(which: str, allow_off: bool = False) -> tuple[str, str] | None:
        """Prompt for one shift's start and end, optionally accepting OFF."""
        label = f"{which} start time" + (", or OFF to clear this weekday" if allow_off else "")
        start = Wrapper._fetch_typed_time(label, allow_off)
        if start is None:
            return None
        return times.read_shift(start, Wrapper._fetch_typed_time(f"{which} end time"))

    @staticmethod
    def _fetch_typed_time(prompt: str, allow_off: bool = False) -> str | None:
        while True:
            raw = Wrapper._prompt(prompt, hint=times.HINT)
            if raw.lower() == "b":
                raise GoBack
            if allow_off and raw.upper() == "OFF":
                return None
            if times.read_time(raw):
                return raw
            Wrapper._warn(times.not_a_time(raw))

    @staticmethod
    def fetch_pay_rate(prompt: str, default: str = "") -> str:
        """Prompt for an hourly pay rate such as 19.12."""
        while True:
            raw = Wrapper._prompt(prompt, hint="Dollars per hour, such as 19.12", default=default)
            if raw.lower() == "b":
                raise GoBack
            try:
                return parse_pay_rate(raw)
            except ValidationError as exc:
                Wrapper._warn(str(exc))

    @staticmethod
    def _fetch_parsed(prompt: str, parse, default: str = "") -> str:
        """Ask until ``parse`` accepts the answer."""
        while True:
            raw = Wrapper._prompt(prompt, default=default)
            if raw.lower() == "b":
                raise GoBack
            try:
                return parse(raw)
            except ValidationError as exc:
                Wrapper._warn(str(exc))

    @staticmethod
    def _yes_no(prompt: str) -> bool:
        while True:
            raw = Wrapper._prompt(prompt, hint="y / n").lower()
            if raw in ("y", "yes"):
                return True
            if raw in ("n", "no"):
                return False
            if raw == "b":
                raise GoBack
            Wrapper._warn("Please enter y or n.")

    @staticmethod
    def fetch_year(prompt: str) -> str:
        """Prompt for a four-digit year. Raises GoBack or QuitApp on escape."""
        while True:
            raw = Wrapper._prompt(prompt, hint="YYYY")

            if raw.lower() == "b":
                raise GoBack
            try:
                return parse_year(raw)
            except ValidationError as exc:
                Wrapper._warn(str(exc))
                continue

    @staticmethod
    def _confirm(message: str) -> bool:
        """Ask the user to confirm a destructive action. Returns True only on 'y'."""
        print(f"    {c('⚠  ' + message, Color.YELLOW)}")
        while True:
            raw = input(c("    Confirm [y/n]: ", Color.DIM)).strip().lower()
            if raw == "exit()":
                raise QuitApp
            if raw in ("y", "yes"):
                return True
            if raw == "b":
                raise GoBack
            if raw in ("n", "no", ""):
                return False
            Wrapper._warn("Please enter y or n.")

    @staticmethod
    def _prompt(label: str, hint: str = "", default: str = "") -> str:
        """Render a styled input prompt. Enter alone gives the default, if there is one."""
        if default:
            hint = "; ".join(part for part in (hint, f"Enter for {default}") if part)
        if hint:
            print(c(f"  ({hint})", Color.DIM))
        raw = input(c(f"  ▶ {label}: ", Color.CYAN)).strip()
        if raw.casefold() == "exit()":
            raise QuitApp
        return raw or default

    # ─── Display Helpers ──────────────────────────────────────────────────────

    @staticmethod
    def _header(title: str, tag: str):
        tag_color = {
            "CREATE": Color.GREEN,
            "RESTORE": Color.GREEN,
            "UPDATE": Color.YELLOW,
            "DELETE": Color.RED,
        }.get(tag, Color.CYAN)
        print()
        print(f"  {c(f'[{tag}]', tag_color + Color.BOLD)} {c(title, Color.BOLD)}")
        print(c("  " + "─" * 42, Color.DIM))

    @staticmethod
    def _footer():
        print(c("  " + "─" * 42, Color.DIM))
        print()

    @staticmethod
    def _success(msg: str):
        print(f"\n    {c('✔  ' + msg, Color.GREEN)}")

    @staticmethod
    def _error(msg: str):
        print(f"\n    {c('✘  ' + msg, Color.RED)}")

    @staticmethod
    def _warn(msg: str):
        print(f"    {c('⚠  ' + msg, Color.YELLOW)}")

    @staticmethod
    def _cancelled():
        print(c("\n    Operation cancelled.", Color.DIM))
