from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import hmac
import hashlib
import json
from pathlib import Path
import secrets
import threading
import time


@dataclass(frozen=True)
class Item:
    id: str
    text: str
    timestamp: float


class History:
    def __init__(self, limit: int = 50):
        self._items: deque[Item] = deque(maxlen=limit)
        self._lock = threading.Lock()

    def add(self, text: str) -> Item | None:
        with self._lock:
            if self._items and self._items[0].text == text:
                return None
            item = Item(secrets.token_hex(8), text, time.time())
            self._items.appendleft(item)
            return item

    def search(self, query: str = "") -> list[Item]:
        with self._lock:
            return [x for x in self._items if query.casefold() in x.text.casefold()]

    def clear(self) -> None:
        with self._lock:
            self._items.clear()


class Pairing:
    def __init__(self, ttl: int = 300, store: Path | None = None):
        self.ttl = ttl
        self.lock = threading.Lock()
        self.paused = False
        self.tokens: dict[str, float] = {}
        self.store = store
        self.credentials = store.with_name("login.json") if store else None
        self.password_hash = None
        self.login_failures = 0
        self.login_until = 0.0
        if self.credentials and self.credentials.exists():
            try:
                self.password_hash = json.loads(self.credentials.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self.password_hash = None
        self.devices: dict[str, dict] = {}
        if store and store.exists():
            try:
                data = json.loads(store.read_text(encoding="utf-8"))
                self.devices = {k: v for k, v in data.items()
                                if isinstance(v, dict) and v.get("expires", 0) > time.time()}
            except (OSError, ValueError, TypeError):
                self.devices = {}
        self.attempts = 0
        self._renew()

    @staticmethod
    def digest(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def _save(self):
        if self.store:
            self.store.parent.mkdir(parents=True, exist_ok=True)
            temp = self.store.with_suffix(".tmp")
            temp.write_text(json.dumps(self.devices), encoding="utf-8")
            temp.replace(self.store)

    def set_password(self, password: str):
        if not 8 <= len(password) <= 256:
            raise ValueError("Use 8 to 256 characters.")
        if not self.credentials:
            raise ValueError("Password storage is unavailable.")
        salt = secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)
        record = {"salt": salt.hex(), "hash": digest.hex(), "iterations": 600_000}
        with self.lock:
            self.credentials.parent.mkdir(parents=True, exist_ok=True)
            temp = self.credentials.with_suffix(".tmp")
            temp.write_text(json.dumps(record), encoding="utf-8")
            temp.replace(self.credentials)
            self.password_hash = record
            self.tokens.clear()
            self.devices.clear()
            self._save()
            self.login_failures = 0
            self.login_until = 0

    def _issue(self, remember: bool, name: str) -> str:
        token = secrets.token_urlsafe(32)
        if remember and self.store:
            key = self.digest(token)
            self.devices[key] = {"id": secrets.token_hex(8), "name": name[:48] or "My phone",
                                 "expires": time.time() + 30 * 86400}
            try:
                self._save()
            except OSError:
                del self.devices[key]
                raise
        else:
            self.tokens[token] = time.monotonic() + 8 * 3600
        return token

    def login(self, password: str, remember: bool = False, name: str = "My phone") -> str | None:
        with self.lock:
            now = time.monotonic()
            if self.paused or not self.password_hash or now < self.login_until:
                return None
            try:
                record = self.password_hash
                digest = hashlib.pbkdf2_hmac("sha256", password.encode(),
                    bytes.fromhex(record["salt"]), int(record["iterations"]))
                good = hmac.compare_digest(digest.hex(), record["hash"])
            except (KeyError, ValueError, TypeError):
                return None
            if not good:
                self.login_failures += 1
                if self.login_failures >= 5:
                    self.login_until = now + 60
                    self.login_failures = 0
                return None
            self.login_failures = 0
            return self._issue(remember, name)

    def _renew(self):
        self.pin = f"{secrets.randbelow(100_000_000):08d}"
        self.expires = time.monotonic() + self.ttl
        self.attempts = 0

    def code(self) -> str:
        with self.lock:
            if time.monotonic() >= self.expires or self.attempts >= 10:
                self._renew()
            return self.pin

    def pair(self, pin: str, remember: bool = False, name: str = "My phone") -> str | None:
        with self.lock:
            now = time.monotonic()
            if self.paused or now >= self.expires or self.attempts >= 10:
                return None
            self.attempts += 1
            if not hmac.compare_digest(self.pin.encode(), pin.encode()):
                return None
            self.tokens = {k: v for k, v in self.tokens.items() if v > now}
            token = self._issue(remember, name)
            self._renew()
            return token

    def valid(self, token: str) -> bool:
        with self.lock:
            device = self.devices.get(self.digest(token))
            return not self.paused and (self.tokens.get(token, 0) > time.monotonic()
                                       or bool(device and device["expires"] > time.time()))

    def list_devices(self) -> list[dict]:
        with self.lock:
            return [dict(v) for v in self.devices.values() if v["expires"] > time.time()]

    def revoke(self, device_id: str):
        with self.lock:
            self.devices = {k: v for k, v in self.devices.items() if v["id"] != device_id}
            self._save()

    def forget(self, token: str):
        with self.lock:
            self.tokens.pop(token, None)
            if self.devices.pop(self.digest(token), None) is not None:
                self._save()

    def pause(self, value: bool):
        with self.lock:
            self.paused = value
            self.tokens.clear()
            self.devices.clear()
            self._save()
            self._renew()
