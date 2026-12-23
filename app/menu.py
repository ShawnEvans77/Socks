"""The terminal app. This is what SocksCmd.exe runs.

    py -m app.menu                       the full screen app
    py -m app.menu make "shawn evans"    make a timesheet without it (--help for the rest)
"""

import sys

from src.utils import places


def _interactive() -> bool:
    return all(stream is not None and stream.isatty() for stream in (sys.stdin, sys.stdout))


def _open() -> int:
    # Imported here, so the commands start without the interface.
    from app.tui import SocksApp

    app = SocksApp()
    app.run()
    if not app.problem:
        return 0
    log = places.data_folder() / "socks.log"
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as file:
            file.write(app.problem + "\n")
    except OSError:
        pass
    print(f"\n  Socks ran into a problem and has to close. Details are in {log}")
    try:
        input("  Press Enter to close this window. ")  # the window closes with the program
    except (KeyboardInterrupt, EOFError):
        pass
    return 1


def start(arguments: list[str] | None = None) -> int:
    from app import commands
    from src.utils.terminal import prepare

    arguments = sys.argv[1:] if arguments is None else arguments
    prepare("Socks")
    if arguments or not _interactive():
        return commands.run(arguments)
    return _open()


if __name__ == "__main__":
    sys.exit(start())
