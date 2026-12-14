"""Start the Socks web app:  py -m web  [--port 5050] [--no-browser]"""

import argparse
import socket
import sys
import threading
import webbrowser

HOST = "127.0.0.1"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Socks web app on this computer.")
    parser.add_argument("--port", type=int, default=5050, help="port to use (default 5050)")
    parser.add_argument("--no-browser", action="store_true", help="don't open the browser")
    args = parser.parse_args()

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind((HOST, args.port))
        except OSError:
            sys.exit(
                f"\n  Port {args.port} is already in use. Socks may already be running;\n"
                f"  try http://{HOST}:{args.port}/ or start it with:  py -m web --port {args.port + 1}\n"
            )

    from werkzeug.serving import make_server
    from src.objects.sheet_writer import warm_up
    from web.app import create_app

    app = create_app()
    # The port is open from here on, so the browser can be sent to it right away.
    server = make_server(HOST, args.port, app, threaded=True)
    url = f"http://{HOST}:{args.port}/"

    print()
    print("  SOCKS is running.")
    print(f"  Open {url} in your browser.")
    print("  Press Ctrl+C in this window to stop it.")
    print()

    if not args.no_browser:
        threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
    # Get the PDF tools ready once the first page is out of the way.
    warming = threading.Timer(1.5, warm_up, args=(str(app.config["TEMPLATE_PDF"]),))
    warming.daemon = True
    warming.start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
