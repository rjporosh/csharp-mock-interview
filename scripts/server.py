"""Local web server for the browser interview. Binds 127.0.0.1 only; standard library only.

Serves the page (ui/index.html) and a small JSON API over the session folder (see session.py).
"""
from __future__ import annotations

import json
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import session as S
from history import HistoryError, load_history

PAGE = Path(__file__).resolve().parent / "ui" / "index.html"
MAX_BODY = 512 * 1024
PREFERRED_PORT = 5178  # fixed, so the page's saved light/dark choice survives sessions
HISTORY_POINTS = 10


def _history(path: Path) -> list[dict]:
    try:
        sessions = load_history(path)
    except HistoryError:
        return []
    return [{"date": s["date"], "level": s["level"], "percent": s["percent"]} for s in sessions[-HISTORY_POINTS:]]


class _Server(ThreadingHTTPServer):
    # Never share a port: on Windows SO_REUSEADDR would let a second server steal one in use.
    allow_reuse_address = False
    daemon_threads = True


def make_server(folder: Path, *, port: int, context, history_path: Path) -> ThreadingHTTPServer:
    """context: a dict, or a function computed again for each new round (last score, weakest topics)."""
    folder = Path(folder)
    cache: dict[int, dict] = {}

    def current_context(round_no: int) -> dict:
        if not callable(context):
            return context
        if round_no not in cache:
            cache.clear()
            cache[round_no] = context()
        return cache[round_no]

    class Handler(BaseHTTPRequestHandler):
        server_version = "csharp-interview"

        def log_message(self, *args):  # keep Claude's tool output clean
            pass

        def _host_ok(self) -> bool:
            # Refuse other Host names so a web page elsewhere can't reach this server (DNS rebinding).
            port_now = self.server.server_address[1]
            return self.headers.get("Host", "") in (f"127.0.0.1:{port_now}", f"localhost:{port_now}")

        def _send(self, status: int, body: bytes, ctype: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; "
                             "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, doc) -> None:
            self._send(status, json.dumps(doc, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def do_GET(self):
            if not self._host_ok():
                return self._json(HTTPStatus.FORBIDDEN, {"error": "forbidden host"})
            path = self.path.split("?", 1)[0]
            if path in ("/", "/index.html"):
                return self._send(HTTPStatus.OK, PAGE.read_bytes(), "text/html; charset=utf-8")
            if path == "/api/state":
                st = S.state(folder)
                st["context"] = current_context(st["round"])
                st["history"] = _history(history_path)
                return self._json(HTTPStatus.OK, st)
            return self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def do_POST(self):
            if not self._host_ok():
                return self._json(HTTPStatus.FORBIDDEN, {"error": "forbidden host"})
            actions = {"/api/setup": S.save_setup, "/api/draft": S.save_draft, "/api/answers": S.save_answers,
                       "/api/again": S.start_over, "/api/exit": S.close}
            action = actions.get(self.path)
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = -1
            if length < 0 or length > MAX_BODY:
                self.close_connection = True
                remaining = min(max(length, 0), 4 * MAX_BODY)  # drain so the client sees the reply
                while remaining > 0:
                    chunk = self.rfile.read(min(65536, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                return self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "request too large"})
            raw = self.rfile.read(length)  # read before any reply, or Windows resets the connection
            if action is None:
                return self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            try:
                body = json.loads(raw.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                return self._json(HTTPStatus.BAD_REQUEST, {"error": "body must be JSON"})
            try:
                action(folder, body)
            except S.UiConflict as e:
                return self._json(HTTPStatus.CONFLICT, {"error": str(e)})
            except S.UiError as e:
                return self._json(HTTPStatus.BAD_REQUEST, {"error": str(e)})
            self._json(HTTPStatus.OK, {"ok": True, "phase": S.phase(folder)})
            if self.path == "/api/exit":  # reply first, then stop serving
                threading.Thread(target=self.server.shutdown, daemon=True).start()

    return _Server(("127.0.0.1", port), Handler)


def serve(folder: Path, *, port: int | None, context, history_path: Path, open_browser: bool) -> None:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    httpd = None
    for p in ([port] if port is not None else [PREFERRED_PORT, 0]):
        try:
            httpd = make_server(folder, port=p, context=context, history_path=history_path)
            break
        except OSError:
            continue
    if httpd is None:
        raise OSError(f"cannot listen on 127.0.0.1:{port}")
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    (folder / "server.json").write_text(json.dumps({"url": url}), encoding="utf-8")
    print(json.dumps({"url": url}), flush=True)
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass  # Claude shows the link instead
    try:
        httpd.serve_forever()
    finally:
        httpd.server_close()
    print(json.dumps({"closed": True}), flush=True)
