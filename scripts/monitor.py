"""Loopback only. No command endpoint, no arbitrary file serving."""

from store import (
    init,
    ROOT,
    HERE,
    need,
    put,
    get,
    log,
    launch,
    lock,
    snapshot,
    os,
    sys,
    time,
    json,
)
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import http.client, hashlib, socket
import sqlite3
import gpm
import management as mg
import queue_jobs as q
import re

IDENT = hashlib.sha256((str(ROOT) + "|reports-v4-community").encode()).hexdigest()[:18]


def online(port):
    if not port:
        return False
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=0.65)
    try:
        c.request("GET", "/health")
        return c.getresponse().read(100) == IDENT.encode()
    except (OSError, http.client.HTTPException):
        return False
    finally:
        c.close()


def ensure(preferred=None):
    with lock("monitor", 12):
        port = get("port")
        if not online(port):
            pid = launch(HERE / "monitor.py", preferred or get("preferred", 8765))
            for _ in range(90):
                time.sleep(0.1)
                port = get("port")
                if online(port):
                    break
                need(pid.poll() is None, "Không khởi động được trang local")
            else:
                raise RuntimeError("Quá thời gian chờ trang local")
        return "http://localhost:" + str(port)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if (
            self.headers.get("Host")
            not in (
                "localhost:" + str(self.server.server_port),
                "127.0.0.1:" + str(self.server.server_port),
            )
            or self.headers.get("Sec-Fetch-Site") == "cross-site"
            and self.path not in ("/", "/demo")
        ):
            return self.send_error(403)
        if self.path == "/health":
            data = IDENT.encode()
            mime = "text/plain"
        elif self.path == "/":
            data = (HERE / "monitor.html").read_bytes()
            mime = "text/html"
        elif self.path == "/demo":
            data = (HERE / "demo.html").read_bytes()
            mime = "text/html"
        elif re.fullmatch(
            r"/art/UC[A-Za-z0-9_-]{22}/(avatar.png|banner.jpg)", self.path
        ):
            _, _, channel, name = self.path.split("/")
            path = ROOT / "data" / "art" / channel / name
            if not path.is_file() or not path.resolve().is_relative_to(
                (ROOT / "data" / "art").resolve()
            ):
                return self.send_error(404)
            data = path.read_bytes()
            mime = "image/png" if name.endswith(".png") else "image/jpeg"
        elif re.fullmatch(r"/reports/UC[A-Za-z0-9_-]{22}", self.path):
            from youtube_public import cached

            channel = self.path.split("/")[-1]
            matches = mg.st.rows("SELECT alias FROM links WHERE channel=?", channel)
            if not matches:
                return self.send_error(404)
            report = mg.inventory(matches[0]["alias"], details=True)[0]
            report["yt"] = cached(channel, details=True)
            data = json.dumps(report, ensure_ascii=False).encode()
            mime = "application/json"
        elif self.path == "/state":
            from community_status import overview
            state = snapshot()
            state["community"] = overview(state["links"])
            data = json.dumps(state, ensure_ascii=False).encode()
            mime = "application/json"
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header(
            "Content-Type",
            mime if mime.startswith("image/") else mime + "; charset=utf-8",
        )
        self.send_header("Content-Length", str(len(data)))
        self.send_header(
            "Cache-Control",
            "private, max-age=3600" if mime.startswith("image/") else "no-store",
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; img-src 'self'; connect-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.end_headers()
        try:
            self.wfile.write(data)
        except OSError:
            pass


def poll():
    last = None
    while True:
        try:
            try:
                gpm.refresh()
            except Exception:
                pass
            status = get("connection")
            if status != last:
                log(status or "Đang kiểm tra GPM")
                last = status
        except (OSError, sqlite3.Error, ValueError):
            # Report stale data in the browser and retry on the next poll.
            last = None
        time.sleep(8)


def stock_poll():
    while get("monitor_pid") == os.getpid():
        try:
            from youtube_public import expire_cache

            expire_cache()
            q.refresh_all()
            if get("history_dirty"):
                mg.export_history()
        except (OSError, ValueError, sqlite3.Error) as exc:
            log("Kiểm tra thư mục · " + str(exc)[:200])
        time.sleep(30)


def serve(p):
    init()

    class Server(ThreadingHTTPServer):
        allow_reuse_address = False

        def server_bind(self):
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            super().server_bind()

    try:
        s = Server(("127.0.0.1", p), Handler)
    except OSError:
        s = Server(("127.0.0.1", 0), Handler)
    port = s.server_port
    put("port", port)
    put("monitor_pid", os.getpid())
    log("Theo dõi tại http://localhost:" + str(port))
    print("http://localhost:" + str(port), flush=True)
    Thread(target=poll, daemon=True).start()
    Thread(target=stock_poll, daemon=True).start()
    s.timeout = 0.6
    try:
        while get("monitor_pid") == os.getpid():
            s.handle_request()
    finally:
        s.server_close()


if __name__ == "__main__":
    serve(int(sys.argv[1]) if len(sys.argv) > 1 else 8765)
