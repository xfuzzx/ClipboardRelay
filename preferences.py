"""Remember the selected network without saving clipboard data or credentials."""
from __future__ import annotations

import ipaddress
import json
import os
from pathlib import Path

NETBIRD_MODE = "NetBird (secure)"


class Preferences:
    def __init__(self, path: Path):
        self.path = path
        self.default: dict | None = None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return
            mode = data.get("mode")
            address = data.get("address")
            if mode not in ("netbird", "lan") or not isinstance(address, str):
                return
            ip = ipaddress.IPv4Address(address)
            if ip.is_unspecified or ip.is_loopback or ip.is_multicast:
                return
            self.default = {"mode": mode, "address": str(ip)}
        except (OSError, ValueError):
            pass

    def save(self, mode: str | None = None, address: str | None = None):
        if mode is None:
            data = None
        else:
            if mode not in ("netbird", "lan") or not address:
                raise ValueError("A connected address is required.")
            ip = ipaddress.IPv4Address(address)
            if ip.is_unspecified or ip.is_loopback or ip.is_multicast:
                raise ValueError("Choose a network address.")
            data = {"mode": mode, "address": str(ip)}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(data), encoding="utf-8")
        temp.replace(self.path)
        self.default = data

    def selected_host(self, fallback: str) -> str:
        if not self.default:
            return fallback
        return NETBIRD_MODE if self.default["mode"] == "netbird" else self.default["address"]
