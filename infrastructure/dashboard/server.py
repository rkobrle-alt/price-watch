"""Small same-origin HTTP surface restricted to the Supervisor ingress proxy."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from core.state import StateStoreError
from infrastructure.dashboard.catalog import Dashboard
from infrastructure.dashboard.receipts import _scan
from infrastructure.dashboard.mail import _decode

_ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
           "/advisor.js": ("advisor.js", "text/javascript"),
           "/receipt.js": ("receipt.js", "text/javascript"),
           "/style.css": ("style.css", "text/css"), "/shopping.js": ("shopping.js", "text/javascript")}


class _Handler(BaseHTTPRequestHandler):
    timeout = 10

    def log_message(self, format: str, *args: object) -> None:
        """Keep ingress paths and product choices out of logs."""

    def _reply(self, status: int, value: object, mime: str = "application/json") -> None:
        body = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src https:; object-src 'none'; base-uri 'none'; frame-ancestors 'self'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        """Serve fixed assets or a bounded catalog operation."""
        path = self.path.partition("?")[0]
        app = self.server.dashboard
        now = datetime.now(UTC)
        try:
            if self.command == "POST":
                size = int(self.headers.get("Content-Length", "0"))
                limit = {"/edit": 1024, "/shopping": 65536, "/scan": 3600004, "/mail": 5242880}.get(path, 0)
                mime = "application/octet-stream" if path in ("/scan", "/mail") else "application/json"
                if (self.headers.get("X-Price-Watch") != "1" or self.headers.get_content_type() != mime
                        or not 0 < size <= limit):
                    self.rfile.read(max(0, min(size, 1025)))
                    self._reply(403, {})
                    return
                payload = self.rfile.read(size)
                if path == "/mail":
                    self._reply(200, {"texts": _decode(payload)})
                    return
                if path == "/scan":
                    self._reply(200, _scan(payload))
                    return
                command = json.loads(payload)
                if not isinstance(command, dict):
                    raise ValueError
                result = app.edit(command) if path == "/edit" else app.shopping.view(now, command)
            elif path == "/diagnostics":
                result = app.diagnostics.report()
            elif path == "/shopping":
                result = app.shopping.view(now)
            elif path in _ASSETS:
                file, mime = _ASSETS[path]
                self._reply(200, Path(__file__).with_name(file).read_bytes(), mime)
                return
            elif path == "/catalog":
                result = app.catalog(now)
            elif path.startswith("/history/"):
                result = app.history(path[9:], now)
            else:
                self._reply(404, {})
                return
        except (ValueError, TypeError, LookupError, RecursionError):
            self._reply(400, {})
            return
        except FileExistsError:
            self._reply(409, {})
            return
        except (OSError, sqlite3.Error, StateStoreError):
            self._reply(503, {})
            return
        self._reply(200, result)

    do_POST = do_GET


class _Ingress(ThreadingHTTPServer):
    def verify_request(self, request: object, client_address: tuple) -> bool:
        """Trust only the Supervisor network peer, never forwarded addresses."""
        return client_address[0] == "172.30.32.2"


@contextmanager
def serve_dashboard(app: Dashboard, address: tuple[str, int] = ("0.0.0.0", 8099)) -> Iterator[ThreadingHTTPServer]:
    """Start and stop the ingress listener with the monitoring process."""
    with _Ingress(address, _Handler) as server:
        server.dashboard = app
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()
