from contextlib import ExitStack, contextmanager
from types import SimpleNamespace
from unittest.mock import patch

from app import main as app_main
from app.work_days import WorkDaysFlow
from crud import crud as crud_app
from crud import wrapper as wrapper_module
from src.constants import filenames, guide
from src.constants.schedule import DAYS_PER_PAY_PERIOD, WEEKDAYS
from src.objects.pay_table import PayTable
from src.objects.schedule_table import ScheduleTable
from src.objects.sheet_writer import SheetWriter
from src.utils.database import (
    DuplicateError,
    Employee,
    PayPeriod,
    SocksDatabase,
    ValidationError,
)


@contextmanager
def use_guide_tables(pay_table=None, schedule_table=None):
    with ExitStack() as stack:
        if pay_table is not None:
            stack.enter_context(patch.object(guide.Tables.pay_table, "_value_", pay_table))
        if schedule_table is not None:
            stack.enter_context(patch.object(guide.Tables.schedule_table, "_value_", schedule_table))
        yield


def weekly_schedule():
    return [[] for _ in WEEKDAYS]


PERIOD = "2026-04-05"


def pay_table(due="04/20/2026", pay="04/30/2026"):
    period = PayPeriod("1", "04/05/2026", "04/18/2026", due, pay)
    return PayTable(SimpleNamespace(
        prints_period_dates=lambda: True, list_pay_periods=lambda: [period],
        list_invalid_dates=lambda: [],
    ), ensure_schema=False)


def schedule_table(name="Shawn Evans", schedule=None, emplid="90000001", **details):
    employee = Employee(name, emplid, schedule or weekly_schedule(), **details)
    return ScheduleTable(SimpleNamespace(list_employees=lambda: [employee]), ensure_schema=False)
