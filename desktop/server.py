"""The same Flask app the web version runs, started quietly for the window."""

from __future__ import annotations

import socket
import time

HOST = "127.0.0.1"
# The theme someone picks is remembered for this address, so use the same port
# every time and take any other one only when it is busy.
_PORT = 47625


class Server:
    """Holds its port from the start, so the window can open before Flask is loaded."""

    def __init__(self, port: int = _PORT):
        for wait in (0.1, 0.2, 0.3, None):  # a window that just closed may still hold it
            try:
                self._socket = self._listen(port)
                break
            except OSError:
                if wait is None:
                    self._socket = self._listen(0)
                else:
                    time.sleep(wait)
        self.url = f"http://{HOST}:{self._socket.getsockname()[1]}/"

    @staticmethod
    def _listen(port: int) -> socket.socket:
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows lets programs share a port otherwise
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            listener.bind((HOST, port))
            listener.listen(64)
        except OSError:
            listener.close()
            raise
        return listener

    def run(self) -> None:
        """Answer requests until the program ends."""
        from werkzeug.serving import make_server

        from web.app import create_app

        host, port = self._socket.getsockname()
        make_server(host, port, create_app(), threaded=True, fd=self._socket.fileno()).serve_forever()
