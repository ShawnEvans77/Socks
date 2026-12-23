"""Every test works in a temporary SOCKS_HOME, whatever it was set to before, so none
can reach a real database or timesheet folder. Python runs this before any test module."""

import os
import tempfile

_home = tempfile.TemporaryDirectory(prefix="socks-tests-", ignore_cleanup_errors=True)
os.environ["SOCKS_HOME"] = _home.name
