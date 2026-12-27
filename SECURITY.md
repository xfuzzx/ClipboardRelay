# Security

Use the relay only on a trusted LAN or private VPN. Never expose its port to
the public internet. Prefer HTTPS with a certificate trusted by your phone.
LAN HTTP exposes data and credentials to anyone able to observe that traffic.

NetBird HTTPS uses a locally generated CA. Export and transfer only the public
CA certificate. Verify its SHA-256 fingerprint before trusting it. Keep all
private keys, login files and device tokens out of repositories and releases.
Remove the CA from your phone if you no longer trust or use it.

Restrict access to the intended phone and PC in VPN and firewall policies.
Disable Auto sync when sharing is unnecessary. Pause / revoke invalidates
sessions, including remembered devices.

Report vulnerabilities privately through the repository's security reporting
feature if enabled. Avoid posting secrets or exploit details in public issues.
