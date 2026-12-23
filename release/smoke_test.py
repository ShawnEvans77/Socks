"""Use the built programs like someone who just downloaded them.

    py release/smoke_test.py <folder with Socks.exe and SocksCmd.exe>

Adds an employee and makes a timesheet in the window's app, then makes the same
one in SocksCmd.exe, typing into its real console. Both have to be this version, so a leftover older one fails.
Works in a temporary folder, never on the real data.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.constants.version import VERSION  # noqa: E402


def address(pid: int) -> str | None:
    """Where the copy this test started is listening. A Socks that was already open has another port."""
    listed = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True).stdout
    for line in listed.splitlines():
        parts = line.split()
        if len(parts) == 5 and parts[3] == "LISTENING" and parts[4] == str(pid):
            return f"http://{parts[1]}"
    return None


def ask(home: Path, url: str, path: str, body: dict | None = None):
    request = urllib.request.Request(
        url + path, json.dumps(body).encode() if body else None, {"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.load(response)
    except urllib.error.HTTPError as refused:
        raise SystemExit(f"{path} was refused ({refused.code}): {refused.read().decode()}\n{_log(home)}") from None


def test_window(program: Path, home: Path, env: dict) -> tuple[int, str]:
    started = time.perf_counter()
    socks = subprocess.Popen([program], env=env)
    try:
        # The cache appears once the window itself is up, not only the server.
        while not (home / "window" / "EBWebView").is_dir():
            if socks.poll() is not None or time.perf_counter() - started > 60:
                sys.exit(f"The window never opened. {_log(home)}")
            time.sleep(0.05)
        url = address(socks.pid)
        assert url, "Socks.exe is not listening"
        assert ask(home, url, "/api/home")["employees"] == [], "a new copy has no employees"
        print(f"Socks.exe answered {time.perf_counter() - started:.1f} seconds after it was opened")
        running = ask(home, url, "/api/update")["current"]
        assert running == VERSION, f"Socks.exe is version {running}, not {VERSION}"

        week = [["09:00", "17:00", "", ""] if 1 <= day <= 3 else ["", "", "", ""] for day in range(7)]
        ask(home, url, "/api/employees/add", {
            "first": "Test", "last": "Person", "emplid": "12345678", "payRate": "20",
            "department": "Math", "deptNumber": "700-12", "extension": "0042", "schedule": week,
        })
        period = ask(home, url, "/api/pay-periods")["rows"][0]["number"]
        made = ask(home, url, "/api/timesheet", {"employee": "Test Person", "period": period, "changes": "none"})
        pdf = home / "timesheets" / made["file"]
        assert made["total"] > 0 and pdf.read_bytes().startswith(b"%PDF")
        print(f"Socks.exe made {made['file']}, {made['total']:g} hours")

        # Opening it again hands over to the window that is already there.
        assert subprocess.run([program], env=env, timeout=20).returncode == 0
        assert socks.poll() is None
        pdf.unlink()
        return int(period), made["file"]
    finally:
        socks.kill()


def test_terminal(program: list, home: Path, env: dict, period: int, file_name: str) -> None:
    """Makes the timesheet by typing in the full screen app, then with one command."""
    pdf = home / "timesheets" / file_name
    hidden = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW, wShowWindow=0)
    started = time.perf_counter()
    socks = subprocess.Popen(
        program, env=env, creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=hidden)

    def use(*steps) -> str:
        driven = subprocess.run(
            [sys.executable, Path(__file__).with_name("drive_console.py"), str(socks.pid), json.dumps(steps)],
            capture_output=True, encoding="utf-8", timeout=120,
        )
        if driven.returncode:
            sys.exit(f"SocksCmd.exe failed.\n{driven.stdout}{driven.stderr}\n{_log(home)}")
        return driven.stdout

    try:
        use(["Test Person", ""])
        print(f"SocksCmd.exe was up {time.perf_counter() - started:.1f} seconds after it was opened")
        # Without a pay period for today it asks for one by itself, and p does nothing there.
        shown = use(["Test Person", "test person\r"], [["did anything change?", "which pay period?"], ""])
        if "did anything change?" in shown:
            use(["did anything change?", "p"])
        use(["which pay period?", f"{period}\r"], [f"pay period {period}", "n"], [file_name, "\r"],
            ["a name, or / for more", "/quit\r"])
        if socks.wait(20) or not pdf.is_file():
            sys.exit(f"SocksCmd.exe made no timesheet.\n{_log(home)}")
    finally:
        socks.kill()
    print(f"SocksCmd.exe made {pdf.name}")

    pdf.unlink()

    def command(*words: str) -> str:
        done = subprocess.run([*program, *words], env=env, timeout=60, capture_output=True, encoding="utf-8")
        if done.returncode:
            sys.exit(f"SocksCmd.exe {' '.join(words)} failed.\n{done.stdout}\n{done.stderr}")
        return done.stdout

    version = command("--version").strip()
    assert version == f"Socks {VERSION}", f"SocksCmd.exe is {version}, not {VERSION}"
    assert str(pdf) in command("make", "test person", "--period", str(period)) and pdf.is_file()
    print(f"SocksCmd.exe make made {pdf.name}")


def _log(home: Path) -> str:
    log = home / "socks.log"
    return log.read_text(encoding="utf-8") if log.is_file() else "There is no log."


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory(prefix="socks-smoke-", ignore_cleanup_errors=True) as temp:
        home = Path(temp).resolve()
        env = {**os.environ, "SOCKS_HOME": str(home)}
        number, file_name = test_window(folder / "Socks.exe", home, env)
        test_terminal([folder / "SocksCmd.exe"], home, env, number, file_name)
        if (home / "socks.log").is_file():
            sys.exit(f"Something was logged:\n{_log(home)}")
    print("Both programs work.")
