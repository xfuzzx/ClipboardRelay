from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import pathlib
import queue
import socket
import ssl
import sys
import threading

from core import History, Pairing
from clipboard_watcher import MAX_TEXT

ASSETS = pathlib.Path(getattr(sys, "_MEIPASS", pathlib.Path(__file__).parent)) / "web"
NETWORKS = tuple(ipaddress.ip_network(n) for n in
                 ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "127.0.0.0/8"))


def allowed_ip(value: str) -> bool:
    try:
        addr = ipaddress.ip_address(value)
        return any(addr in net for net in NETWORKS)
    except ValueError:
        return False


def lan_addresses() -> list[str]:
    found = set()
    try:
        found.update(x[4][0] for x in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET))
    except OSError:
        pass
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 80))
            found.add(s.getsockname()[0])
    except OSError:
        pass
    return sorted((a for a in found if allowed_ip(a) and not a.startswith("127.")),
                  key=lambda a: (a.startswith("100."), a))


class Relay:
    def __init__(self, history: History, pairing: Pairing, inbox: queue.Queue):
        self.history, self.pairing, self.inbox = history, pairing, inbox
        self.httpd = None
        self.thread = None
        self.url = ""

    def start(self, host: str, port: int, cert: str = "", key: str = "", peer_network=None):
        if not allowed_ip(host) or host == "0.0.0.0":
            raise ValueError("Choose a private LAN, Tailscale or loopback IPv4 address")
        if peer_network is not None and ipaddress.ip_address(host) not in peer_network:
            raise ValueError("Bind address must belong to the NetBird network")
        relay = self

        class Handler(BaseHTTPRequestHandler):
            server_version = "ClipboardRelay"

            def log_message(self, fmt, *args):
                pass  # Never log PINs, tokens or clipboard content.

            def reply(self, status, body, content_type="application/json"):
                if not isinstance(body, bytes):
                    body = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Permissions-Policy", "camera=(self), microphone=()")
                self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; frame-ancestors 'none'")
                self.end_headers()
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def permitted(self):
                expected = f"{host}:{self.server.server_port}"
                origin = self.headers.get("Origin")
                return (allowed_ip(self.client_address[0]) and self.headers.get("Host") == expected
                        and (peer_network is None or ipaddress.ip_address(self.client_address[0]) in peer_network)
                        and (origin is None or origin == relay.url))

            def authenticated(self):
                auth = self.headers.get("Authorization", "")
                return auth.startswith("Bearer ") and relay.pairing.valid(auth[7:])

            def do_GET(self):
                if not self.permitted():
                    return self.reply(403, {})
                path = self.path.split("?", 1)[0]
                if path == "/api/history":
                    if not self.authenticated():
                        return self.reply(401, {})
                    return self.reply(200, [{"id": x.id, "text": x.text, "time": x.timestamp}
                                            for x in relay.history.search()])
                files = {"/": ("index.html", "text/html; charset=utf-8"),
                         "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                         "/qr.js": ("qr.js", "text/javascript; charset=utf-8"),
                         "/style.css": ("style.css", "text/css; charset=utf-8"),
                         "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
                         "/icon.png": ("icon.png", "image/png")}
                if path not in files:
                    return self.reply(404, {})
                name, mime = files[path]
                return self.reply(200, (ASSETS / name).read_bytes(), mime)

            def do_POST(self):
                if not self.permitted():
                    return self.reply(403, {})
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                    if not 0 < size <= MAX_TEXT * 6 + 1024:
                        return self.reply(413, {})
                    self.connection.settimeout(5)
                    data = json.loads(self.rfile.read(size))
                    if not isinstance(data, dict):
                        raise ValueError()
                    if self.path == "/api/pair":
                        pin = data.get("pin", "")
                        name = data.get("name", "My phone")
                        if not isinstance(name, str):
                            return self.reply(400, {})
                        token = relay.pairing.pair(pin[:32], data.get("remember") is True,
                                                   name.strip()[:48]) if isinstance(pin, str) else None
                        return self.reply(200, {"token": token}) if token else self.reply(401, {})
                    if self.path == "/api/login":
                        password = data.get("password", "")
                        name = data.get("name", "My phone")
                        if not isinstance(password, str) or not isinstance(name, str) or len(password) > 256:
                            return self.reply(400, {})
                        token = relay.pairing.login(password, data.get("remember") is True, name.strip()[:48])
                        return self.reply(200, {"token": token}) if token else self.reply(401, {})
                    if self.path == "/api/forget":
                        if not self.authenticated():
                            return self.reply(401, {})
                        self.headers.get("Authorization", "")
                        relay.pairing.forget(self.headers["Authorization"][7:])
                        return self.reply(200, {"ok": True})
                    if self.path == "/api/send":
                        if not self.authenticated():
                            return self.reply(401, {})
                        text = data.get("text")
                        if not isinstance(text, str) or not text or len(text.encode("utf-8")) > MAX_TEXT:
                            return self.reply(400, {})
                        try:
                            relay.inbox.put_nowait(text)
                        except queue.Full:
                            return self.reply(429, {})
                        return self.reply(200, {"ok": True})
                    return self.reply(404, {})
                except (ValueError, UnicodeError, OSError):
                    return self.reply(400, {})

        self.httpd = ThreadingHTTPServer((host, port), Handler)
        self.httpd.daemon_threads = True
        try:
            if cert:
                context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                context.load_cert_chain(cert, key or None)
                self.httpd.socket = context.wrap_socket(self.httpd.socket, server_side=True)
            scheme = "https" if cert else "http"
            self.url = f"{scheme}://{host}:{self.httpd.server_port}"
            self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
            self.thread.start()
        except Exception:
            self.httpd.server_close()
            raise

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None
