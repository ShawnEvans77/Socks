"""Use a program in a real Windows console: wait for words on its screen, then type.

    py release/drive_console.py <process id> <steps as JSON>

A step is [words to wait for, what to type next]. Given a list of words, any will do.
This joins the other program's console, so the smoke test runs it as its own process.
"""

import ctypes
import json
import sys
import time
from ctypes import wintypes

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_KEY_EVENT = 1


class _KeyEvent(ctypes.Structure):
    _fields_ = [
        ("down", wintypes.BOOL), ("repeat", wintypes.WORD), ("key", wintypes.WORD),
        ("scan", wintypes.WORD), ("char", wintypes.WCHAR), ("control", wintypes.DWORD),
    ]


class _InputRecord(ctypes.Structure):
    # The real one is a union, and a key is its largest member.
    _fields_ = [("kind", wintypes.WORD), ("key", _KeyEvent)]


class _BufferInfo(ctypes.Structure):
    _fields_ = [
        ("size", wintypes._COORD), ("cursor", wintypes._COORD), ("attributes", wintypes.WORD),
        ("window", wintypes.SMALL_RECT), ("largest", wintypes._COORD),
    ]


kernel32.CreateFileW.restype = wintypes.HANDLE
kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
    wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.GetConsoleScreenBufferInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(_BufferInfo)]
kernel32.ReadConsoleOutputCharacterW.argtypes = [
    wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes._COORD, ctypes.POINTER(wintypes.DWORD)]
kernel32.WriteConsoleInputW.argtypes = [
    wintypes.HANDLE, ctypes.POINTER(_InputRecord), wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]


def _open(name: str) -> int:
    handle = kernel32.CreateFileW(name, 0xC0000000, 3, None, 3, 0, None)
    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    return handle


def screen() -> str:
    # Opened each time, because a full screen program switches to another buffer.
    output = _open("CONOUT$")
    try:
        info, count = _BufferInfo(), wintypes.DWORD()
        if not kernel32.GetConsoleScreenBufferInfo(output, ctypes.byref(info)):
            raise ctypes.WinError(ctypes.get_last_error())
        width, lines = info.size.X, []
        for row in range(info.window.Top, info.window.Bottom + 1):
            text = ctypes.create_unicode_buffer(width + 1)
            kernel32.ReadConsoleOutputCharacterW(
                output, text, width, wintypes._COORD(0, row), ctypes.byref(count))
            lines.append(text.value.rstrip())
        return "\n".join(lines)
    finally:
        kernel32.CloseHandle(output)


def type_in(text: str) -> None:
    keys = _open("CONIN$")
    try:
        for char in text:
            key = {"\r": 0x0D, "\x1b": 0x1B}.get(char, 0)
            for down in (True, False):
                record = _InputRecord(_KEY_EVENT, _KeyEvent(down, 1, key, 0, char, 0))
                if not kernel32.WriteConsoleInputW(keys, ctypes.byref(record), 1, ctypes.byref(wintypes.DWORD())):
                    raise ctypes.WinError(ctypes.get_last_error())
    finally:
        kernel32.CloseHandle(keys)


def drive(pid: int, steps: list, seconds: float = 30) -> str:
    """Returns what the screen showed at the end, or raises TimeoutError with it."""
    kernel32.FreeConsole()
    if not kernel32.AttachConsole(pid):
        raise ctypes.WinError(ctypes.get_last_error())
    shown = ""
    for words, typed in steps:
        words = [words] if isinstance(words, str) else words
        until = time.monotonic() + seconds
        while not any(word in (shown := screen()) for word in words):
            if time.monotonic() > until:
                raise TimeoutError(f"{' or '.join(words)!r} never appeared. The screen says:\n{shown}")
            time.sleep(0.05)
        type_in(typed)
    return shown


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        print(drive(int(sys.argv[1]), json.loads(sys.argv[2])))
    except (OSError, TimeoutError) as problem:
        print(problem)
        sys.exit(1)
