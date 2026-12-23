"""Getting the terminal window ready."""

import sys


def prepare(title: str) -> None:
    """Name the window, and let older Windows consoles show colors and symbols."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    if sys.platform != "win32":
        return
    import ctypes

    kernel32 = ctypes.windll.kernel32
    kernel32.SetConsoleTitleW(title)
    kernel32.GetStdHandle.restype = ctypes.c_void_p
    output = ctypes.c_void_p(kernel32.GetStdHandle(-11))
    mode = ctypes.c_ulong()
    if kernel32.GetConsoleMode(output, ctypes.byref(mode)):
        kernel32.SetConsoleMode(output, mode.value | 0x4)  # colors
