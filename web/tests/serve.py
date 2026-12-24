"""Serve the built site for the browser tests (standard library only).

    python web/tests/serve.py [--dir web/dist] [--port 8791]

The site is served under /MechanicsCanvas/, as on GitHub Pages, so that an address that only
works at the root of a server is noticed.
"""

from __future__ import annotations

import argparse
import contextlib
import functools
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

DIST = Path(__file__).resolve().parent.parent / "dist"
PREFIX = "/MechanicsCanvas"


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript",
        ".mjs": "text/javascript",
        ".wasm": "application/wasm",
        ".webmanifest": "application/manifest+json",
        ".svg": "image/svg+xml",
    }

    def translate_path(self, path: str) -> str:
        if not path.startswith(f"{PREFIX}/"):
            return str(Path(self.directory) / "outside-the-site")
        return super().translate_path(path[len(PREFIX) :])

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "max-age=600")
        super().end_headers()

    def log_message(self, *args: Any) -> None:
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128

    def handle_error(self, request: Any, client_address: Any) -> None:
        # A stopped worker drops its downloads; that is expected.
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--dir", type=Path, default=DIST, help="folder to serve")
    parser.add_argument("--port", type=int, default=8791)
    args = parser.parse_args()
    handler = functools.partial(Handler, directory=str(args.dir.resolve()))
    with Server(("127.0.0.1", args.port), handler) as server:
        print(f"serving at http://127.0.0.1:{args.port}{PREFIX}/", flush=True)
        with contextlib.suppress(KeyboardInterrupt):
            server.serve_forever()


if __name__ == "__main__":
    main()
