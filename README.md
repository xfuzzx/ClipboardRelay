# Clipboard Relay

Private Windows-to-phone text clipboard sharing. NetBird provides automatic HTTPS; trusted LANs use HTTP by default. Other private VPNs can use a manually configured certificate.

## Privacy

Clipboard history is held in memory. Auto sync is off at launch. Optional password hashes, remembered device token hashes, network preferences, and local TLS keys are stored in the Windows user profile. The phone may store a remembered token locally. The app includes no analytics, advertising, or hosted clipboard storage. VPN providers have their own policies.

## Security

Never expose the relay to the public internet. Restrict access to your devices using firewall and VPN policies. LAN HTTP is unencrypted. Prefer trusted HTTPS. Use Trusted devices to revoke access and Pause / revoke to invalidate sessions. Keep private keys secret. Report vulnerabilities privately through GitHub security reporting if enabled.

## Build

Use Windows and Python 3.14. The source includes a PyInstaller build script, tests, and a GitHub Actions release workflow.
