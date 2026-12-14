import re
import sys
import unicodedata


class Color:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RED = "\033[91m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    CYAN = "\033[96m"
    WHITE = "\033[97m"


_ANSI_ESCAPE = re.compile(r"\033\[[0-9;]*m")


def color(text: object, *codes: str) -> str:
    return "".join(codes) + str(text) + Color.RESET


def visible_width(text: str) -> int:
    plain = _ANSI_ESCAPE.sub("", text)
    return sum(
        2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
        for char in plain
    )


def pad(text: str, width: int) -> str:
    return text + " " * max(0, width - visible_width(text))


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
