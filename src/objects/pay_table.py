import datetime as dt

from ..constants.schedule import DAYS_PER_PAY_PERIOD
from ..utils.database import DATE_FORMAT, SocksDatabase, parse_existing_date


class PayTable:
    """In-memory view of payroll periods and invalid dates.

    A period is known by its start date ("2026-12-13"), because its number comes
    round again every year.
    """

    def __init__(self, database: SocksDatabase | None = None, ensure_schema: bool = True):
        self.db = database or SocksDatabase()
        if ensure_schema:
            self.db.ensure_schema()

        self.prints_dates = self.db.prints_period_dates()
        periods = self.db.list_pay_periods()
        self.pay_dict, self.number_dict, self.payment_dict = {}, {}, {}
        for period in periods:
            start, end = map(self.str_to_datetime, (period.start_date, period.end_date))
            key = f"{start:%Y-%m-%d}"
            self.pay_dict[key] = (start, end)
            self.number_dict[key] = int(period.pay_period)
            self.payment_dict[key] = (period.due_date, period.pay_date)
        self.invalid_dates = [
            self.str_to_datetime(value) for value in self.db.list_invalid_dates()
        ]

    @staticmethod
    def str_to_datetime(date_str: str) -> dt.datetime:
        normalized = parse_existing_date(date_str)
        return dt.datetime.strptime(normalized, DATE_FORMAT)

    @staticmethod
    def date_str(date: dt.datetime) -> str:
        return date.strftime("%m/%d")

    @staticmethod
    def dated_str(date: dt.datetime) -> str:
        return date.strftime("%m/%d/%y")

    def get_period_dates(self, pay_period: str) -> list[dt.datetime]:
        return [
            self.date_offset(pay_period, offset)
            for offset in range(DAYS_PER_PAY_PERIOD)
        ]

    def get_invalid_dates(self) -> list[dt.datetime]:
        return list(self.invalid_dates)

    def get_pay_dict(self) -> dict[str, tuple[dt.datetime, dt.datetime]]:
        return dict(self.pay_dict)

    def number(self, pay_period: str) -> int:
        return self.number_dict[pay_period]

    def date_offset(self, pay_period: str, offset: int) -> dt.datetime:
        return self.pay_dict[pay_period][0] + dt.timedelta(days=offset)

    def start_date_string(self, pay_period: str) -> str:
        return self.dated_str(self.pay_dict[pay_period][0])

    def end_date_string(self, pay_period: str) -> str:
        return self.dated_str(self.pay_dict[pay_period][1])

    def period_label(self, pay_period: str, dates: bool | None = None) -> str:
        """The pay period as the PDF prints it. Follows the setting unless told."""
        if not (self.prints_dates if dates is None else dates):
            return str(self.number(pay_period))
        return (
            f"{self.number(pay_period)}: {self.start_date_string(pay_period)} - "
            f"{self.end_date_string(pay_period)}"
        )

    def due_date_string(self, pay_period: str) -> str:
        return self.payment_dict[pay_period][0]

    def pay_date_string(self, pay_period: str) -> str:
        return self.payment_dict[pay_period][1]

    def has_pay_period(self, pay_period: str) -> bool:
        return pay_period in self.pay_dict
