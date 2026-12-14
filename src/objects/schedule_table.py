from typing import List

from ..utils.database import SocksDatabase, normalize_shift_segments


class ScheduleTable:
    """Loads employee schedules and EMPLIDs from the Socks database."""

    def __init__(self, database: SocksDatabase | None = None, ensure_schema: bool = True):
        self.db = database or SocksDatabase()
        self.schedule_dict = {}
        self.emplid_dict = {}
        self.pay_rate_dict = {}
        self.department_dict = {}
        self.dept_number_dict = {}
        self.extension_dict = {}
        self.missed_days_dict = {}
        self.missed_split_shifts_dict = {}
        self.extra_days_dict = {}

        if ensure_schema:
            self.db.ensure_schema()
        for employee in self.db.list_employees():
            self._cache_employee(employee)

    def add_employee(self, employee) -> None:
        """Add a newly created employee to the in-memory schedule cache."""

        self._cache_employee(employee)

    def remove_employee(self, name: str) -> None:
        """Forget a deleted or renamed employee."""

        for saved in (
            self.schedule_dict, self.emplid_dict, self.pay_rate_dict,
            self.department_dict, self.dept_number_dict, self.extension_dict,
            self.missed_days_dict, self.missed_split_shifts_dict, self.extra_days_dict,
        ):
            saved.pop(name.strip().lower(), None)

    def _cache_employee(self, employee) -> None:
        name = employee.name.lower()
        self.schedule_dict[name] = [list(day) for day in employee.schedule]
        self.emplid_dict[name] = employee.emplid
        self.pay_rate_dict[name] = employee.pay_rate
        self.department_dict[name] = employee.department
        self.dept_number_dict[name] = employee.dept_number
        self.extension_dict[name] = employee.extension
        self.missed_days_dict[name] = set()
        self.missed_split_shifts_dict[name] = {}
        self.extra_days_dict[name] = {}

    def get(self, name: str) -> List[List[tuple[str, str]]]:
        """Return Sunday-through-Saturday lists of work intervals."""

        return self.schedule_dict[name.lower()]

    def has_name(self, name: str) -> bool:
        """Return whether an employee exists in the database."""

        return name.strip().lower() in self.schedule_dict

    def get_emplid(self, name: str) -> str | None:
        """Return the employee's saved EMPLID, if one has been entered."""

        return self.emplid_dict[name.strip().lower()]

    def set_emplid(self, name: str, emplid: str) -> str:
        """Save an employee's EMPLID in the database and refresh the cache."""

        normalized_name = name.strip().lower()
        saved_emplid = self.db.set_employee_emplid(name, emplid)
        self.emplid_dict[normalized_name] = saved_emplid
        return saved_emplid

    def get_department(self, name: str) -> str:
        """Return the employee's department, such as "Learning Center"."""

        return self.department_dict[name.strip().lower()]

    def set_department(self, name: str, department: str) -> str:
        """Save an employee's department in the database and refresh the cache."""

        saved = self.db.set_employee_department(name, department)
        self.department_dict[name.strip().lower()] = saved
        return saved

    def get_dept_number(self, name: str) -> str:
        """Return the employee's department number, such as "885-54"."""

        return self.dept_number_dict[name.strip().lower()]

    def set_dept_number(self, name: str, dept_number: str) -> str:
        """Save an employee's department number in the database and refresh the cache."""

        saved = self.db.set_employee_dept_number(name, dept_number)
        self.dept_number_dict[name.strip().lower()] = saved
        return saved

    def get_extension(self, name: str) -> str:
        """Return the phone extension of the employee's department, such as "5821"."""

        return self.extension_dict[name.strip().lower()]

    def set_extension(self, name: str, extension: str) -> str:
        """Save the department's extension in the database and refresh the cache."""

        saved = self.db.set_employee_extension(name, extension)
        self.extension_dict[name.strip().lower()] = saved
        return saved

    def get_pay_rate(self, name: str) -> str:
        """Return the employee's hourly pay rate, such as "19.12"."""

        return self.pay_rate_dict[name.strip().lower()]

    def set_pay_rate(self, name: str, pay_rate: str) -> str:
        """Save an employee's hourly pay rate in the database and refresh the cache."""

        normalized_name = name.strip().lower()
        saved_rate = self.db.set_employee_pay_rate(name, pay_rate)
        self.pay_rate_dict[normalized_name] = saved_rate
        return saved_rate

    def add_missed_days(self, name: str, missed_days: set):
        """Record an employee's missed dates for the current timesheet."""

        self.missed_days_dict[name.lower()] = missed_days

    def get_missed_days(self, name: str) -> set:
        """Return the employee's missed dates for the current timesheet."""

        return self.missed_days_dict[name.lower()]

    def add_missed_split_shifts(self, name: str, missed_shifts: dict):
        """Record split intervals missed on specific dates for this timesheet."""

        self.missed_split_shifts_dict[name.lower()] = {
            date: {tuple(segment) for segment in segments}
            for date, segments in missed_shifts.items()
        }

    def get_missed_split_shifts(self, name: str) -> dict:
        """Return missed split intervals keyed by date for this timesheet."""

        return self.missed_split_shifts_dict[name.lower()]

    def add_extra_days(self, name: str, extra_days: dict):
        """Store one or two worked intervals per date for this timesheet."""

        self.extra_days_dict[name.lower()] = {
            date: normalize_shift_segments(segments)
            for date, segments in extra_days.items()
        }

    def get_extra_days(self, name: str) -> dict:
        """Return manually entered hours keyed by date."""

        return self.extra_days_dict[name.lower()]
