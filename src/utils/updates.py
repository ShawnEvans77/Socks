"""Is there a newer Socks? Asks GitHub once per start, and says nothing when it can't.

Socks never needs the internet: with no connection, or GitHub down, the answer
is simply "nothing newer". Only the downloaded programs ask by themselves, since a
copy run from source is updated with git. Settings asks from any copy.
``SOCKS_PRETEND_VERSION=1.0.0`` makes any copy ask as if it were that version, for testing.

An update downloads the release's SocksSetup.exe and runs it with /SILENT. The
installer closes Socks, replaces its files (never the database or timesheets) and,
with /reopen=window or /reopen=cmd, opens that program again.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from ..constants.version import VERSION
from . import places

REPO = "ShawnEvans77/Socks"
_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
_DOWNLOADS = f"https://github.com/{REPO}/releases/download/"
_INSTALLER = "SocksSetup.exe"
_VERSION = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")
_FOLDER = "socks-update-"


class UpdateError(Exception):
    """Something to tell the person; Socks itself keeps working."""


@dataclass(frozen=True)
class Release:
    version: str
    installer: str
    size: int
    page: str
    # The "What's new" lines for this version, from its release notes.
    notes: tuple[str, ...] = ()


_MARKS = re.compile(r"\*\*|\*|`")


def whats_new(body: str | None, version: str) -> tuple[str, ...]:
    """The bullet lines under "## What's new in <version>" in release notes, without Markdown."""
    lines, inside = [], False
    for line in body.splitlines() if isinstance(body, str) else ():
        if line.startswith("## "):
            if inside:
                break
            inside = line.strip().casefold() == f"## what's new in {version}".casefold()
        elif inside and line.startswith("- "):
            lines.append(_MARKS.sub("", line[2:]).strip())
    return tuple(lines)


def current() -> str:
    return os.environ.get("SOCKS_PRETEND_VERSION", "").strip() or VERSION


def asks() -> bool:
    return places.PACKAGED or bool(os.environ.get("SOCKS_PRETEND_VERSION", "").strip())


def _number(version: str) -> tuple[int, int, int] | None:
    found = _VERSION.fullmatch(version.strip()) if isinstance(version, str) else None
    return tuple(int(part) for part in found.groups()) if found else None


def _open(url: str, timeout: float):
    import urllib.request  # slow to load, and only needed here

    request = urllib.request.Request(url, headers={"User-Agent": "Socks", "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(request, timeout=timeout)


def is_newer(release: Release | None) -> bool:
    """Whether it is newer than this copy, even one that can't update itself."""
    newest, ours = _number(release.version) if release else None, _number(current())
    return newest is not None and ours is not None and newest > ours


def _fetch(timeout: float) -> Release | None:
    """The latest published release, newer or not. None when GitHub can't be reached."""
    try:
        with _open(_LATEST, timeout) as response:
            latest = json.load(response)
        version = latest["tag_name"]
        if _number(version) is None:
            return None
        for asset in latest["assets"]:
            url = asset["browser_download_url"]
            # Only ever the installer from this project's own releases.
            if asset["name"] == _INSTALLER and isinstance(url, str) and url.startswith(_DOWNLOADS):
                number = version.lstrip("v")
                return Release(
                    number, url, int(asset["size"]), str(latest["html_url"]),
                    whats_new(latest.get("body"), number),
                )
    except Exception:  # offline, timed out, rate limited, odd answer: nothing newer
        pass
    return None


_lock = threading.Lock()
_answer: list[Release | None] = []
_answered = threading.Event()
# The latest release GitHub named, newer or not, once it has been asked.
_seen: list[Release] = []


def _ask(timeout: float) -> Release | None:
    latest = _fetch(timeout)
    if latest is not None:
        _seen[:] = [latest]
    return latest if is_newer(latest) else None


def check_now(timeout: float = 8) -> Release | None:
    """Ask GitHub again, because someone pressed Check for updates. Any copy asks then.

    Returns the latest release, newer or not, or None when GitHub can't be reached.
    """
    latest = _fetch(timeout)
    with _lock:
        if latest is not None:
            _seen[:] = [latest]
            if asks():
                _answer[:] = [latest if is_newer(latest) else None]
                _answered.set()
    return latest


def seen() -> Release | None:
    """The latest release from the last time GitHub answered, if it has."""
    return _seen[0] if _seen else None


def offers(release: Release | None) -> bool:
    """Whether this copy can update to it: only the downloaded programs update themselves."""
    return asks() and is_newer(release)


def newer(timeout: float = 4) -> Release | None:
    """The newest release when it is newer than this copy, asked once per start."""
    if not asks():
        return None
    with _lock:
        if not _answer:
            _answer.append(_ask(timeout))
            _answered.set()
        return _answer[0]


def _clear_old_downloads() -> None:
    """The installer of the last update, now done with. One less than an hour old may still be running."""
    for folder in Path(tempfile.gettempdir()).glob(_FOLDER + "*"):
        try:
            if time.time() - folder.stat().st_mtime > 3600:
                shutil.rmtree(folder, ignore_errors=True)
        except OSError:
            pass


def _start() -> None:
    _clear_old_downloads()
    newer()


def check_soon() -> None:
    """Ask in the background, so the answer is ready before anyone looks."""
    if asks():
        threading.Thread(target=_start, daemon=True).start()


def wait(seconds: float) -> Release | None:
    """Give the check started by check_soon a moment to answer. Offline it gives up quickly."""
    if asks():
        _answered.wait(seconds)
    return known()


def known() -> Release | None:
    """The answer if it has come back, without waiting for it."""
    return _answer[0] if _answer else None


def forget() -> None:
    with _lock:
        _answer.clear()
        _answered.clear()
        _seen.clear()


def download(release: Release) -> Path:
    try:
        folder = Path(tempfile.mkdtemp(prefix=_FOLDER))
    except OSError as exc:
        raise UpdateError("Couldn't save the update. Check that the disk isn't full and try again.") from exc
    path = folder / _INSTALLER
    try:
        with _open(release.installer, 30) as response, path.open("wb") as file:
            while chunk := response.read(1 << 16):
                file.write(chunk)
    except Exception as exc:
        shutil.rmtree(folder, ignore_errors=True)
        raise UpdateError("Couldn't download the update. Check the internet connection and try again.") from exc
    try:
        with path.open("rb") as file:
            whole = file.read(2) == b"MZ" and path.stat().st_size == release.size
    except OSError:  # an antivirus can take the file away
        whole = False
    if not whole:
        shutil.rmtree(folder, ignore_errors=True)
        raise UpdateError("The update didn't download properly. Try again.")
    # Left for the installer, which is still running when Socks closes. The next start clears it.
    return path


def start_installer(path: Path, reopen: str) -> None:
    """Hand over to the installer. The caller should close right after."""
    if sys.platform != "win32":
        raise UpdateError("Updates only install on Windows.")
    try:
        subprocess.Popen(
            [str(path), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/reopen={reopen}"],
            close_fds=True,
        )
    except OSError as exc:
        raise UpdateError("Couldn't start the update. Try again.") from exc
