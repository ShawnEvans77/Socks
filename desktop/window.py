"""The window: its size, its colors, and what the pages may ask it to do."""

from __future__ import annotations

import json
import logging
import os
import re
import webbrowser
from pathlib import Path
from urllib.parse import quote

from src.utils import places, updates

from . import windows

_log = logging.getLogger("socks")
_COLOR = re.compile(r"#[0-9a-f]{6}")
_WIDTH, _HEIGHT = 1180, 860
_SMALLEST = (400, 480)


class Memory:
    """The window's size and colors from last time, in window.json."""

    def __init__(self, path: Path):
        self._path = path
        self.width, self.height, self.maximized = _WIDTH, _HEIGHT, False
        self.top, self.page = "#8a2447", "#f0e2e7"
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.width, self.height = int(saved["width"]), int(saved["height"])
            self.maximized = saved["maximized"] is True
            self.set_colors(saved["top"], saved["page"])
        except (OSError, ValueError, KeyError, TypeError):
            pass
        # The screen can be smaller than last time.
        room = windows.room_on_screen()
        self.width = max(_SMALLEST[0], min(self.width, room[0]))
        self.height = max(_SMALLEST[1], min(self.height, room[1]))

    def set_colors(self, top: str, page: str) -> bool:
        if not all(isinstance(color, str) and _COLOR.fullmatch(color) for color in (top, page)):
            return False
        self.top, self.page = top, page
        return True

    def save(self) -> None:
        keep = {key: value for key, value in vars(self).items() if not key.startswith("_")}
        try:
            self._path.write_text(json.dumps(keep), encoding="utf-8")
        except OSError:
            _log.exception("Couldn't remember the window")


class Shell:
    """What shell.js can call. Every method without an underscore is open to the page."""

    def __init__(self, url: str, memory: Memory):
        self._url, self._memory = url, memory
        self._window = None

    def look(self, top: str, page: str) -> None:
        if self._memory.set_colors(top, page):
            windows.color_title_bar(_handle(self._window), self._memory.top)

    def open_timesheet(self, name: str) -> None:
        # Only a PDF that is really in the timesheets folder, never a path.
        folder = places.timesheets()
        if not isinstance(name, str) or name not in {path.name for path in folder.glob("*.pdf")}:
            windows.say("That timesheet doesn't exist anymore.")
            return
        try:
            os.startfile(folder / name)
        except OSError:  # nothing on this computer opens PDFs, but a browser can
            webbrowser.open(f"{self._url}timesheets/{quote(name)}")

    def update(self) -> str:
        """Download the newest Socks and let its installer take over. Returns what went wrong, if anything."""
        release = updates.newer()
        if release is None:
            return "Couldn't reach GitHub. Check the internet connection and try again."
        try:
            updates.start_installer(updates.download(release), reopen="window")
        except updates.UpdateError as exc:
            return str(exc)
        # Closing saves the window's size, and frees the port for the new version.
        self._window.destroy()
        return ""


def _handle(window) -> int:
    return window.native.Handle.ToInt64()


def open_window(url: str, only_one: windows.OnlyOne, when_open) -> None:
    """Show Socks and wait until its window is closed."""
    import webview
    from webview.platforms import winforms

    if not winforms.is_chromium:
        if windows.say(
            "Socks needs the Microsoft Edge WebView2 Runtime, which is free and usually "
            "already part of Windows.\n\nPress OK to get it from Microsoft. Then open Socks again.",
            question=True,
        ):
            webbrowser.open("https://go.microsoft.com/fwlink/p/?LinkId=2124703")
        return

    memory = Memory(places.data_folder() / "window.json")
    shell = Shell(url, memory)
    window = webview.create_window(
        "Socks", url, js_api=shell, width=memory.width, height=memory.height,
        maximized=memory.maximized, min_size=_SMALLEST, background_color=memory.page,
        text_select=True, zoomable=True,
    )
    shell._window = window
    script = Path(__file__).with_name("shell.js").read_text(encoding="utf-8")

    def allow_right_click(sender, args):
        if args.IsSuccess:
            sender.CoreWebView2.Settings.AreDefaultContextMenusEnabled = True

    def made():
        windows.color_title_bar(_handle(window), memory.top)
        window.native.webview.CoreWebView2InitializationCompleted += allow_right_click

    def closing():
        form = window.native
        memory.maximized = str(form.WindowState) == "Maximized"
        size = form.Bounds if str(form.WindowState) == "Normal" else form.RestoreBounds
        memory.width, memory.height = int(size.Width / form._scale), int(size.Height / form._scale)
        memory.save()

    def leave():
        # Everything is saved by now, and the next window wants this one's port.
        logging.shutdown()
        windows.end_program()

    window.events.before_show += made
    window.events.loaded += lambda: window.evaluate_js(script)
    window.events.closing += closing
    window.events.closed += leave
    # Not before the window is there: opening Socks twice at once calls straight away.
    window.events.shown += lambda: only_one.when_called(lambda: windows.bring_forward(_handle(window)))

    # Title bars ignore the monitor's color profile. Pages have to as well, or the
    # title bar and the header under it would be two different maroons.
    options = "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"
    os.environ[options] = f"{os.environ.get(options, '')} --force-color-profile=srgb".strip()
    webview.settings["ALLOW_DOWNLOADS"] = True
    webview.settings["ALLOW_FILE_URLS"] = False
    webview.start(
        when_open, args=(window,), private_mode=False,
        storage_path=str(places.data_folder() / "window"),
        icon=str(Path(__file__).with_name("socks.ico")),
    )
