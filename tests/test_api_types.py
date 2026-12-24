"""The types in frontend/src/api.ts against what Flask really sends.

A key renamed, added or removed on one side only fails here, and so does a value
of another type.
"""

import datetime as dt
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

# Imported first so the app's shared tables never touch the real database.
from tests.support import SocksDatabase, ValidationError, weekly_schedule

from src.constants import payroll
from src.utils import places
from web.app import create_app

SOURCE = Path(__file__).resolve().parent.parent / "frontend" / "src"
PLAIN = {"string": str, "number": (int, float), "boolean": bool, "null": type(None)}


def split(text, mark):
    """Split at every mark that isn't inside brackets."""
    parts, depth = [""], 0
    for char in text:
        depth += (char in "{[(<") - (char in "}])>")
        if char == mark and not depth:
            parts.append("")
        else:
            parts[-1] += char
    return [part.strip() for part in parts if part.strip()]


class Types:
    """Reads the interfaces and types of a file, and checks values against them."""

    def __init__(self, text):
        text = re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.S)
        self.kinds = dict(re.findall(r"^export interface (\w+) (\{.*?^\})", text, re.M | re.S))
        self.interfaces = set(self.kinds)
        # A type ends where the next line isn't indented.
        self.kinds.update(re.findall(r"^export type (\w+) =(.*(?:\n[ \t]+.*)*)", text, re.M))
        self.seen = set()

    def fields(self, kind):
        """{key: (required, kind)} for an object type."""
        first, *others = split(kind, "&")
        if others:
            return self.fields(first) | self.fields(" & ".join(others))
        if picked := re.fullmatch(r"Pick<(\w+),(.*)>", kind, re.S):
            keys = re.findall(r"'(\w+)'", picked[2])
            return {key: self.fields(picked[1])[key] for key in keys}
        if not kind.startswith("{"):
            return self.fields(self.kinds[kind])
        lines = split(kind[1:-1].replace("\n", ";"), ";")
        found = [re.fullmatch(r"(\w+)(\??): (.+)", line).groups() for line in lines]
        return {key: (not optional, each) for key, optional, each in found}

    def problems(self, kind, value, at):
        """Everything about the value that isn't as the type says."""
        kind = kind.strip()
        options = split(kind, "|")
        if len(options) > 1:
            return min((self.problems(option, value, at) for option in options), key=len)
        kind = options[0]
        if kind in self.kinds and kind not in self.interfaces:
            return self.problems(self.kinds[kind], value, at)
        if kind.endswith("[]"):
            if not isinstance(value, list):
                return [f"{at} is not a list"]
            return [text for n, each in enumerate(value) for text in self.problems(kind[:-2], each, f"{at}[{n}]")]
        if kind in PLAIN:
            right = isinstance(value, PLAIN[kind]) and (kind != "number" or not isinstance(value, bool))
            return [] if right else [f"{at} is {value!r}, not a {kind}"]
        if kind.startswith("'"):
            return [] if value == kind.strip("'") else [f"{at} is {value!r}, not {kind}"]
        if kind.startswith("["):
            wanted = split(kind[1:-1], ",")
            if not isinstance(value, list) or len(value) != len(wanted):
                return [f"{at} is not {kind}"]
            return [text for each, one in zip(wanted, value) for text in self.problems(each, one, at)]
        if not isinstance(value, dict):
            return [f"{at} is {value!r}, not {kind}"]
        if record := re.fullmatch(r"Record<string, (\w+)>", kind):
            return [text for key, each in value.items() for text in self.problems(record[1], each, f"{at}.{key}")]

        fields = self.fields(kind)
        self.seen.add(kind)
        self.seen.update((kind, key) for key in value)
        wrong = [f"{at}.{key} is not in api.ts" for key in value if key not in fields]
        for key, (required, each) in fields.items():
            if key in value:
                wrong += self.problems(each, value[key], f"{at}.{key}")
            elif required:
                wrong.append(f"{at}.{key} is not sent")
        return wrong


class ApiTypesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="socks-types-tests-")
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.types = Types("\n".join(
            (SOURCE / name).read_text(encoding="utf-8") for name in ("api.ts", "time.ts")))

        db = SocksDatabase(str(root / "socks.db"))
        db.ensure_schema()
        # This pay period, and the one before it, whose timesheet is still due.
        today = dt.date.today()
        start = today - dt.timedelta(days=(today.weekday() + 1) % 7)
        for number, first, due in (("1", start - dt.timedelta(days=14), today), ("2", start, start + dt.timedelta(days=15))):
            db.create_pay_period(number, *(f"{day:%m/%d/%Y}" for day in (first, due, due + dt.timedelta(days=9))))
        db.create_invalid_date(f"{today:%m/%d/%Y}")
        schedule = weekly_schedule()
        schedule[1] = [("9AM", "12PM"), ("1PM", "2PM")]
        db.create_employee("Ada Test", schedule, "90000001")
        db.create_employee("Bo Test", schedule, None)
        app = create_app(root / "socks.db", places.template_pdf(), root / "timesheets", root / "starter.db")
        self.client = app.test_client()

    def check(self, kind, url, body=None, status=200):
        response = self.client.get(url) if body is None else self.client.post(url, json=body)
        self.assertEqual(response.status_code, status, response.get_data(as_text=True))
        sent = response.get_json()
        problems = self.types.problems(kind, sent, kind)
        self.assertFalse(problems, "\n".join([url, *problems]))
        return sent

    def test_every_answer_has_the_keys_and_types_in_api_ts(self):
        home = self.check("Home", "/api/home")
        self.assertTrue(home["period"] and home["stillDue"])
        make = {"employee": "Ada Test", "period": home["current"], "changes": "none"}
        sheet = self.check("Sheet", "/api/timesheet?employee=Ada+Test")
        self.assertTrue(sheet["period"] and any(day["shifts"] for day in sheet["days"]))
        self.check("Made", "/api/timesheet", make)
        self.check("Timesheets", "/api/timesheets")
        self.check("Employees", "/api/employees")
        self.check("PayPeriods", "/api/pay-periods")
        self.check("DaysOff", "/api/days-off")
        self.check("Settings", "/api/settings")
        self.check("Update", "/api/update")

        self.check("Refusal", "/api/timesheet?employee=Nobody", status=404)
        self.check("Refusal", "/api/timesheet", {**make, "employee": "Bo Test"}, 422)
        self.check("Refusal", "/api/employees/add", {"schedule": [["", "", "", ""]] * 7}, 422)
        self.check("Refusal", "/api/pay-periods/add", {"number": "99"}, 422)
        with patch("web.app.services.generate_timesheet", side_effect=ValidationError("No.")):
            self.check("Refusal", "/api/timesheet", make, 500)

        # Every interface came up, and so did every key that may be left out.
        self.assertEqual(self.types.interfaces - self.types.seen, set())
        for kind in sorted(self.types.interfaces):
            for key in self.types.fields(kind):
                self.assertIn((kind, key), self.types.seen, f"no answer had {kind}.{key}")

    def test_details_ts_has_the_same_limits_as_the_server(self):
        text = (SOURCE / "details.ts").read_text(encoding="utf-8")
        limits = {name: int(most) for name, most in re.findall(r"^const (MAX_\w+) = (\d+)", text, re.M)}
        self.assertEqual(
            limits, {name: most for name, most in vars(payroll).items() if name.startswith("MAX_")})


if __name__ == "__main__":
    unittest.main()
