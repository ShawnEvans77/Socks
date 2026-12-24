from dataclasses import replace

from ..utils.database import Employee, SocksDatabase


def _key(name: str) -> str:
    return " ".join(name.split()).lower()


class ScheduleTable:
    """The saved employees, and what changed for the timesheet being made (never saved)."""

    def __init__(self, database: SocksDatabase | None = None, ensure_schema: bool = True):
        self.db = database or SocksDatabase()
        if ensure_schema:
            self.db.ensure_schema()
        self.employees = {_key(employee.name): employee for employee in self.db.list_employees()}
        self.missed_days = {}
        self.missed_split_shifts = {}
        self.extra_days = {}

    def employee(self, name: str) -> Employee:
        return self.employees[_key(name)]

    def has_name(self, name: str) -> bool:
        return _key(name) in self.employees

    def get(self, name: str) -> tuple:
        """Sunday-through-Saturday tuples of work intervals."""

        return self.employee(name).schedule

    def get_emplid(self, name: str) -> str | None:
        return self.employee(name).emplid

    def set_emplid(self, name: str, emplid: str) -> None:
        # The name as it was saved, because SQLite doesn't match "élodie" to "Élodie".
        employee = self.employee(name)
        saved = self.db.set_employee_emplid(employee.name, emplid)
        self.employees[_key(name)] = replace(employee, emplid=saved)

    def add_missed_days(self, name: str, missed_days: set):
        self.missed_days[_key(name)] = missed_days

    def get_missed_days(self, name: str) -> set:
        return self.missed_days.get(_key(name), set())

    def add_missed_split_shifts(self, name: str, missed_shifts: dict):
        """The intervals missed on each date, as {date: {(start, end)}}."""

        self.missed_split_shifts[_key(name)] = missed_shifts

    def get_missed_split_shifts(self, name: str) -> dict:
        return self.missed_split_shifts.get(_key(name), {})

    def add_extra_days(self, name: str, extra_days: dict):
        """One or two worked intervals for each date, as {date: ((start, end), ...)}."""

        self.extra_days[_key(name)] = extra_days

    def get_extra_days(self, name: str) -> dict:
        return self.extra_days.get(_key(name), {})
