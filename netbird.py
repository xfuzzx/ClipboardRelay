"""Read the installed NetBird client's connection status without changing it."""
from __future__ import annotations

import ipaddress
import os
from pathlib import Path
import re
import subprocess


def parse_status(output: str) -> ipaddress.IPv4Interface | None:
    if not re.search(r"^Management:\s*Connected\b", output, re.MULTILINE | re.IGNORECASE):
        return None
    match = re.search(r"^NetBird IP:\s*([0-9.]+/\d+)\s*$", output, re.MULTILINE | re.IGNORECASE)
    if not match:
        return None
    try:
        address = ipaddress.IPv4Interface(match.group(1))
        if address.ip.is_loopback or address.network.prefixlen < 8 or address.network.prefixlen > 30:
            return None
        return address
    except ValueError:
        return None


def connection() -> tuple[ipaddress.IPv4Interface | None, str]:
    exe = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Netbird" / "netbird.exe"
    if not exe.is_file():
        return None, "NetBird client not found. Install NetBird for Windows."
    try:
        result = subprocess.run([str(exe), "status"], capture_output=True, text=True,
                                timeout=8, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        address = parse_status(result.stdout) if result.returncode == 0 else None
        if address:
            return address, "Connected"
        return None, "NetBird is disconnected. Sign in and connect in the NetBird app."
    except (OSError, subprocess.TimeoutExpired):
        return None, "NetBird status unavailable. Check the client and service."
