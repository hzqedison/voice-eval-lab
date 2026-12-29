"""Separate loopback-only HTTP surface, never mounted on a public Studio server."""
import json
import logging
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .report import report
from .store import encode

STATIC = Path(__file__).parent / "static"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 20

    def handle(self):
        try:
            super().handle()
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            pass

    def send(self, data, mime="application/json", status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; media-src 'self' blob:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def valid_host(self):
        host = self.headers.get("Host")
        port = self.server.server_port
        return (
            host in (f"127.0.0.1:{port}", f"localhost:{port}")
            and self.headers.get("Origin", "http://" + host) == "http://" + host
            and self.headers.get("Sec-Fetch-Site", "none") in ("same-origin", "none")
        )

    def do_GET(self):
        assets = {
            "/": ("index.html", "text/html"),
            "/favicon.svg": ("favicon.svg", "image/svg+xml"),
            "/acoustic.js": ("acoustic.js", "text/javascript"),
            "/human.js": ("human.js", "text/javascript"),
            "/listening.js": ("listening.js", "text/javascript"),
            "/timeline.js": ("timeline.js", "text/javascript"),
            "/transport.js": ("transport.js", "text/javascript"),
            "/listening.css": ("listening.css", "text/css"),
            "/dry.js": ("dry.js", "text/javascript"),
            "/app.js": ("app.js", "text/javascript"),
            "/style.css": ("style.css", "text/css"),
        }
        if not self.valid_host() or self.path not in assets:
            self.send(b"{}", status=404)
            return
        name, mime = assets[self.path]
        self.send((STATIC / name).read_bytes(), mime)

    def do_POST(self):
        if (
            not self.valid_host()
            or self.headers.get("X-Workbench") != "1"
            or self.headers.get_content_type() != "application/json"
        ):
            size = self.headers.get("Content-Length", "0")
            if size.isdigit() and len(size) < 8:
                self.rfile.read(int(size))
            else:
                self.close_connection = True
            self.send(b"{}", status=403)
            return
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 12 * 1024**2:
                self.close_connection = True
                raise ValueError("请求过大或为空")
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError("请求格式错误")
            with self.server.operation() as allowed:
                if not allowed:
                    self.close_connection = True
                    self.send(b"{}", status=503)
                    return
                if self.path == "/api/listening/evidence" and self.server.listening:
                    from .listening.evidence import evidence
                    self.send(evidence(self.server.listening, body), "application/zip")
                    return
                if self.path == "/api/listening/preview" and self.server.listening:
                    self.send(self.server.listening.preview(body), "audio/wav")
                    return
                if self.path == "/api/dry/audio" and self.server.dry:
                    audio = self.server.dry.audio(body["job"], body["kind"], body["sha"])
                    self.send(audio, "audio/wav" if body["kind"] == "dry" else "audio/mpeg")
                    return
                result = self.dispatch(self.path, body)
            payload = encode(result).encode()
        except (ValueError, KeyError, TypeError, OverflowError, OSError) as exc:
            message = str(exc) if isinstance(exc, ValueError) else "参数无效或素材不可读"
            self.send(encode(dict(error=message)).encode(), status=400)
            return
        except Exception:
            logging.exception("工作台请求失败")
            self.send(encode(dict(error="处理失败，请检查本机日志")).encode(), status=500)
            return
        self.send(payload)

    def dispatch(self, path, body):
        db = self.server.store
        dry = self.server.dry
        if self.server.listening and path == "/api/listening/neutral":
            run = dry.detail(body["id"])
            return dict(id=run["id"], name=run["name"],
                        config={k: run["config"].get(k) for k in ("scene", "calibrate")},
                        jobs=[dict(id=j["id"], state=j["state"],
                                   spec={k: j["spec"].get(k) for k in ("title", "voice", "source")},
                                   result={k: (j["result"] or {}).get(k) for k in
                                           ("dry_sha", "output_sha", "seconds", "length")})
                              for j in run["jobs"]])
        if self.server.listening and path == "/api/listening/review":
            return self.server.listening.reviews.request(body)
        if self.server.listening and path == "/api/listening/acoustic":
            return self.server.listening.acoustic.request(body)
        if self.server.listening and path == "/api/listening/analysis":
            return self.server.listening.analysis(body)
        if self.server.listening and path == "/api/listening/state":
            return self.server.listening.state(body)
        if dry and path.startswith("/api/dry/"):
            if path == "/api/dry/options":
                return dry.options()
            if path == "/api/dry/scan":
                return dry.renderer.scan(body["folder"])
            if path == "/api/dry/create":
                return dry.create(body)
            if path == "/api/dry/history":
                return dry.history()
            if path == "/api/dry/detail":
                return dry.detail(body["id"])
            if path == "/api/dry/retry":
                return dry.retry(body["id"])
            if path == "/api/dry/listen":
                return dry.listen(body)
        if path == "/api/library":
            return dict(root=str(db.root), assets=db.assets())
        if path == "/api/folders":
            return db.folders(body["path"])
        if path == "/api/import":
            return db.import_files(body)
        if path == "/api/create":
            return dict(id=db.create(body))
        if path == "/api/labels":
            return db.labels()
        if path == "/api/history":
            return db.history()
        if path == "/api/detail":
            return report(db.detail(body["id"]))
        if path == "/api/action":
            db.action(body["id"], body["command"], body.get("job"))
            return {}
        raise ValueError("未知操作")


class WorkbenchServer(ThreadingHTTPServer):
    listening = None

    def __init__(self, *args, **kwargs):
        self._drain = threading.Condition()
        self._active = 0
        self._closing = False
        super().__init__(*args, **kwargs)

    @contextmanager
    def operation(self):
        # HTTP/1.1 handlers are daemon threads and may outlive the listener.
        # Drain work using the store, without waiting for idle keep-alive sockets.
        with self._drain:
            allowed = not self._closing
            if allowed:
                self._active += 1
        try:
            yield allowed
        finally:
            if allowed:
                with self._drain:
                    self._active -= 1
                    self._drain.notify_all()

    def server_close(self):
        with self._drain:
            self._closing = True
            self._drain.wait_for(lambda: not self._active)
        super().server_close()
        if self.listening:
            self.listening.close()


def serve(store, port, dry=None):
    web = WorkbenchServer(("127.0.0.1", port), Handler)
    web.store = store
    web.dry = dry
    if dry:
        from .listening.service import Listening

        web.listening = Listening(dry)
    return web
