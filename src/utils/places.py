"""Where Socks keeps its files.

Run from the source folder, everything is inside it, as always. The downloaded
programs (Socks.exe and SocksCmd.exe) can't keep anything beside themselves,
because an update replaces that folder. They keep the database in the user's
app data and the timesheets in Documents, and share both.

``SOCKS_HOME`` puts the database and timesheets in a folder of your choice.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from ..constants import filenames

PACKAGED = bool(getattr(sys, "frozen", False))
# The installer leaves its uninstaller beside the programs. Socks.zip has none, and the
# installer never touches the folder it was unzipped to.
INSTALLED = PACKAGED and any(Path(sys.executable).parent.glob("unins*.exe"))
# The files that come with Socks. They are only ever read.
ROOT = Path(sys._MEIPASS) if PACKAGED else Path(__file__).resolve().parents[2]


def _chosen_home() -> Path | None:
    chosen = os.environ.get("SOCKS_HOME", "").strip()
    return Path(chosen).resolve() if chosen else None


def _documents() -> Path:
    """The Documents folder, which OneDrive often moves."""
    if sys.platform == "win32":
        import ctypes

        path = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, path) == 0 and path.value:
            return Path(path.value)
    return Path.home() / "Documents"


def data_folder() -> Path:
    """Where the database of the downloaded programs is, along with their log."""
    if chosen := _chosen_home():
        return chosen
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Socks"
    return Path.home() / ".socks"


def database() -> Path:
    if _chosen_home() or PACKAGED:
        return data_folder() / filenames.database_name
    return _shipped(filenames.database_folder, filenames.database_name)


def timesheets() -> Path:
    if chosen := _chosen_home():
        return chosen / filenames.output_folder
    if PACKAGED:
        return _documents() / "Socks Timesheets"
    return ROOT / filenames.output_folder


def system_fonts() -> Path:
    return Path(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")


def _shipped(*parts: str) -> Path:
    return ROOT.joinpath(filenames.asset_folder, *parts)


def starter_database() -> Path:
    return _shipped(filenames.database_folder, filenames.starter_database_name)


def template_pdf() -> Path:
    return _shipped(filenames.pdf_input_folder, filenames.starting_pdf)
