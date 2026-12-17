"""Run with Python 3.10+ on the reviewer's own computer."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path

from engine import ISSUES, POLICY, POLICY_ID, history, investigate, save_review
from memory import configured_store, MemoryUnavailable

WEB = Path(__file__).parent / "web"
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css")}


def dispatch(store, path, data):
    if path == "/api/investigate":
        return investigate(store, data)
    if path == "/api/history":
        store.retain(history())
        return {"message": "Retained three incident records. Run the same report again."}
    if path == "/api/policy":
        store.retain({POLICY_ID: POLICY})
        return {"message": "Guest expiry rule retained. Try the 45-minute guest report again."}
    if path == "/api/note":
        return save_review(store, data)
    raise ValueError("Unknown action.")


class Handler(BaseHTTPRequestHandler):
    def send(self, body, status=200, mime="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(body)

    def valid_host(self):
        port = self.server.server_port
        return self.headers.get("Host") in {f"127.0.0.1:{port}", f"localhost:{port}"}

    def do_GET(self):
        if not self.valid_host():
            return self.send({"error": "Local requests only."}, 403)
        if self.path in ASSETS:
            file, mime = ASSETS[self.path]
            return self.send((WEB / file).read_bytes(), mime=mime)
        if self.path == "/api/status":
            return self.send({"mode": self.server.store.mode, "remote": hasattr(self.server.store, "reflect"),
                              "examples": [{"title": i.title, "report": i.report} for i in ISSUES]})
        return self.send({"error": "Route not found."}, 404)

    def do_POST(self):
        origin = self.headers.get("Origin")
        if not self.valid_host() or (origin and origin != "http://" + self.headers["Host"]):
            return self.send({"error": "Only the local app can write."}, 403)
        if self.headers.get_content_type() != "application/json":
            return self.send({"error": "Expected JSON."}, 415)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 16384:
                return self.send({"error": "Unsupported request size."}, 413)
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("Expected an object.")
            self.send(dispatch(self.server.store, self.path, data))
        except (ValueError, UnicodeError) as exc:
            self.send({"error": str(exc)[:160]}, 400)
        except MemoryUnavailable as exc:
            self.send({"error": str(exc)}, 502)


def make_server(store, port=8042):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.store = store
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="RecurAI local engineering review")
    parser.add_argument("--port", type=int, default=8042)
    opts = parser.parse_args()
    with make_server(configured_store(), opts.port) as httpd:
        print(f"RecurAI • http://127.0.0.1:{httpd.server_port} • {httpd.store.mode}", flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
