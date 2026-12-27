from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import json
import logging
import os
from pathlib import Path
import queue
import sys
import urllib.request

from core import History, Pairing
from server import Relay, lan_addresses


def singleton():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel.CreateMutexW(None, False, r"Local\ClipboardRelay_9A45")
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() == 183:
        kernel.CloseHandle(handle)
        return None, kernel
    return handle, kernel


def smoke():
    history, pairing = History(), Pairing()
    relay = Relay(history, pairing, queue.Queue(maxsize=32))
    history.add("smoke")
    relay.start("127.0.0.1", 0)
    try:
        def call(path, body=None, token=""):
            headers = {"Content-Type": "application/json"}
            if token:
                headers["Authorization"] = "Bearer " + token
            req = urllib.request.Request(relay.url + path, headers=headers,
                                         data=json.dumps(body).encode() if body is not None else None)
            with urllib.request.urlopen(req, timeout=5) as response:
                return json.load(response)
        token = call("/api/pair", {"pin": pairing.code()})["token"]
        assert call("/api/history", token=token)[0]["text"] == "smoke"
        call("/api/send", {"text": "return"}, token)
        assert relay.inbox.get_nowait() == "return"
        return 0
    finally:
        relay.stop()


def run_smoke():
    # Optional diagnostic file for testing windowed builds without a console.
    report = os.environ.get("CLIPBOARD_RELAY_SMOKE_REPORT")
    def record(message):
        if report:
            with open(report, "a", encoding="utf-8") as stream:
                stream.write(message + "\n")
    record("Smoke test started")
    try:
        result = smoke()
        record(f"Smoke test finished: {result}")
        return result
    except Exception:
        import traceback
        record(traceback.format_exc())
        return 1


def main():
    parser = argparse.ArgumentParser(description="Private clipboard relay")
    parser.add_argument("--host", help="Private IPv4 bind address")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--cert", default="", help="PEM certificate chain for HTTPS")
    parser.add_argument("--key", default="", help="PEM private key")
    parser.add_argument("--smoke-test", action="store_true")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535 or (args.key and not args.cert):
        parser.error("Invalid port or key without certificate")
    if args.smoke_test:
        return run_smoke()
    log_dir = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ClipboardRelay"
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=log_dir / "app.log", level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(message)s")
    handle, kernel = singleton()
    if not handle:
        logging.warning("Another instance is running")
        return 2
    try:
        import tkinter as tk
        from tkinter import messagebox
        from ui import Window
        root = tk.Tk()
        try:
            Window(root, args.host or "NetBird (secure)",
                   args.port, args.cert, args.key, use_saved=not bool(args.host))
        except Exception as exc:
            logging.exception("Startup failed")
            messagebox.showerror("Clipboard Relay", str(exc), parent=root)
            root.destroy()
            return 1
        root.mainloop()
        return 0
    finally:
        kernel.CloseHandle(handle)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        logging.exception("Application failed")
        raise SystemExit(1)
