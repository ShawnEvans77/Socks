"""Start Socks in its own window:  py -m desktop"""

import logging
import os
import sys
import threading
from logging.handlers import RotatingFileHandler

from desktop import windows
from src.utils import places

_log = logging.getLogger("socks")


def _keep_log() -> None:
    """Problems go to socks.log, since a window has no terminal to show them in."""
    handler = RotatingFileHandler(
        places.data_folder() / "socks.log", maxBytes=200_000, backupCount=1,
        encoding="utf-8", delay=True,
    )
    logging.basicConfig(
        handlers=[handler], level=logging.WARNING, format="%(asctime)s %(name)s %(message)s",
    )
    logging.getLogger("werkzeug").setLevel(logging.ERROR)


def main() -> None:
    home = places.data_folder()
    home.mkdir(parents=True, exist_ok=True)
    only_one = windows.OnlyOne(places.database())
    if not only_one.is_first:
        only_one.call_the_first()
        return
    _keep_log()
    if places.PACKAGED:
        windows.trust_own_files(places.ROOT)

    from desktop.server import Server
    from desktop.window import open_window

    server = Server()

    def serve():
        try:
            server.run()
        except Exception as exc:
            _log.exception("The server stopped")
            windows.say(f"Socks couldn't open its data.\n\n{exc}\n\nDetails are in {home}\\socks.log")
            os._exit(1)

    threading.Thread(target=serve, daemon=True).start()

    def when_open(window):
        # Get the PDF tools ready once the first page is out of the way.
        window.events.loaded.wait(30)
        from src.objects.sheet_writer import warm_up

        warm_up(str(places.template_pdf()))

    open_window(server.url, only_one, when_open)


def start() -> None:
    try:
        main()
    except Exception as exc:
        _log.exception("Socks couldn't start")
        windows.say(f"Socks couldn't start.\n\n{exc}")
        sys.exit(1)


if __name__ == "__main__":
    start()
