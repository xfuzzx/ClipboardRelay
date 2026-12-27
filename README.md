# Clipboard Relay

Share text between a Windows PC and a phone browser over a private network.
The desktop app pairs with a PIN or password and keeps clipboard history in memory.
Automatic sharing is off on every launch.

## Connections

* **NetBird** is built in. Connect the PC and phone to the same NetBird network.
  The app detects the PC's NetBird address, creates a local HTTPS certificate,
  and stops the relay when it detects a disconnection.
* **Local LAN** works without NetBird. Select the PC's LAN IPv4 address and
  connect the phone to the same trusted network. LAN mode defaults to HTTP.
* **Other private VPNs**, such as Tailscale, can be used with a manually
  configured private IPv4 address and matching trusted HTTPS certificate.
  The app does not manage or monitor those VPNs. See the command below.

Never forward the relay port to the public internet. Restrict access with your
VPN policy and Windows Firewall. HTTP does not encrypt clipboard data, PINs,
passwords or tokens. Prefer HTTPS for sensitive data.

## Quick start

1. Download the Windows executable from a release or build it below.
2. Connect your chosen network. Select NetBird (secure) or your LAN address.
3. Use **Make as default** to remember the selection. Untick to forget it.
4. Click **Pair phone**, scan the QR with the phone camera or enter the PIN
   at the displayed address. Install the exported public CA on the phone for
   NetBird HTTPS, following the text guide.
5. Use **Send Now** for manual sharing or explicitly enable **Auto sync**.
   Tap **Copy** in the phone browser to copy an item. Keep the page open.
6. Use **Trusted devices** to revoke remembered phones. **Pause / revoke**
   invalidates sessions.

iOS and Android browsers cannot silently synchronize the background clipboard.
The browser requires a user gesture for copying. HTTP may restrict clipboard APIs.

For another VPN or a manually managed certificate, launch with your own values:

```powershell
& ".\ClipboardRelay.exe" --host "<private-ip>" --cert "<certificate-chain.pem>" --key "<private-key.pem>"
```

Replace the placeholders before running. The certificate must cover the selected
IP and be trusted by the phone. The address must be assigned to the PC and be
within a supported private IPv4 range. Keep the key private. Supply these options
again on each launch. Do not select another address with a mismatched certificate.
Address saving is disabled for custom-certificate LAN/VPN mode. The app does
not save certificate paths.

## Build from source

Windows and Python 3.14 are required. From PowerShell in this directory:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\build.ps1
```

The output is `Best Release\ClipboardRelay.exe`. See `Text Guide` for details.
The build script runs unit tests and the source smoke test before freezing.

## Release workflow

The included GitHub Actions workflow builds and tests on Windows. Push a tag
such as `v1.0.0` to create a GitHub Release with the executable and quick guide.
Manual workflow runs produce a build artifact without publishing a release.
No release is created until you run the workflow or push a matching tag.

## Security notes

The relay uses expiring PINs, rate-limited login, bearer sessions, and optional
30-day remembered devices. Passwords are stored as salted PBKDF2 hashes.
Remembered tokens are stored in the browser. History is text-only and lives
in memory. The app does not detect or redact secrets. Use strong passwords.
Protect the local CA private key in the Windows user profile. See
`SECURITY.md` for reporting and trust guidance, and `PRIVACY.md` for the
privacy policy.
