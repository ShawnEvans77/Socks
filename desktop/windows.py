"""The few things Socks asks Windows for directly."""

from __future__ import annotations

import ctypes
import logging
import os
import threading
import zlib
from ctypes import wintypes
from pathlib import Path

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32.CreateEventW.restype = wintypes.HANDLE
_kernel32.CreateEventW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR)
_kernel32.SetEvent.argtypes = (wintypes.HANDLE,)
_kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
_kernel32.GetCurrentProcess.restype = wintypes.HANDLE
_kernel32.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
for _call in (_user32.IsIconic, _user32.SetForegroundWindow):
    _call.argtypes = (wintypes.HWND,)
_user32.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)
_user32.MessageBoxW.argtypes = (wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT)

_log = logging.getLogger("socks")
_ALREADY_EXISTS = 183
_BORDER_COLOR, _CAPTION_COLOR, _TEXT_COLOR = 34, 35, 36


class OnlyOne:
    """Keeps Socks to one window. Opening it again brings that window forward."""

    def __init__(self, database: Path):
        name = f"Local\\Socks-{zlib.crc32(str(database).casefold().encode()):08x}"
        self._event = _kernel32.CreateEventW(None, False, False, name)
        self.is_first = ctypes.get_last_error() != _ALREADY_EXISTS

    def call_the_first(self) -> None:
        _user32.AllowSetForegroundWindow(-1)
        _kernel32.SetEvent(self._event)

    def when_called(self, action) -> None:
        def wait():
            while _kernel32.WaitForSingleObject(self._event, 0xFFFFFFFF) == 0:
                try:
                    action()
                except Exception:  # the next call still has to be heard
                    _log.exception("Couldn't bring the window forward")

        threading.Thread(target=wait, daemon=True).start()


def bring_forward(handle: int) -> None:
    if _user32.IsIconic(handle):
        _user32.ShowWindow(handle, 9)  # restore
    _user32.SetForegroundWindow(handle)


def end_program() -> None:
    """End now. The normal way out waits two seconds for .NET to tidy up."""
    _kernel32.TerminateProcess(_kernel32.GetCurrentProcess(), 0)


def color_title_bar(handle: int, color: str) -> None:
    """Paint the title bar, with white text. Windows 10 ignores this.

    The border needs the color too, or Windows leaves a white line beside the X.
    """
    red, green, blue = (int(color[n:n + 2], 16) for n in (1, 3, 5))
    paint = red | green << 8 | blue << 16
    for attribute, value in ((_BORDER_COLOR, paint), (_CAPTION_COLOR, paint), (_TEXT_COLOR, 0xFFFFFF)):
        number = ctypes.c_int(value)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(handle), attribute, ctypes.byref(number), ctypes.sizeof(number)
        )


def room_on_screen() -> tuple[int, int]:
    """The main screen without its taskbar, at 100% scaling."""
    area = wintypes.RECT()
    _user32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0)
    scale = _user32.GetDpiForSystem() / 96
    return int((area.right - area.left) / scale), int((area.bottom - area.top) / scale)


def say(message: str, question: bool = False) -> bool:
    """A plain message box. With ``question`` it has OK and Cancel; True means OK."""
    return _user32.MessageBoxW(None, message, "Socks", 0x41 if question else 0x30) == 1


def trust_own_files(folder: Path) -> None:
    """Let .NET load the libraries that came with Socks.

    Files unzipped from a download are marked as from the internet, and .NET
    refuses to load them. The installer's files have no mark, so this does nothing.
    """
    mark = ":Zone.Identifier"
    libraries = list(folder.rglob("*.dll"))
    if any(os.path.exists(f"{path}{mark}") for path in libraries if path.name == "Python.Runtime.dll"):
        for path in libraries:
            try:
                os.remove(f"{path}{mark}")
            except OSError:
                pass
