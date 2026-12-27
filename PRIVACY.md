# Privacy Policy

Clipboard Relay shares text only with devices that authenticate to your relay.
The app runs on your Windows PC. It does not include analytics, advertising,
or a hosted clipboard storage service.

## Data handled

Clipboard text and recent history are held in memory during the session.
Auto sync is off on launch and can be enabled explicitly. Sending text to the
PC or copying it on a phone places it on that device's clipboard, which may be
subject to its operating system's clipboard settings.

The PC stores network preferences, optional salted password hashes, remembered
device identifiers and token hashes, and local HTTPS certificates and keys in
the current Windows user's application data folder. The browser can store a
remembered session token locally. App logs are intended to omit clipboard text
and credentials.

## Network and third parties

Data travels over the network you configure. NetBird and any other VPN provider
have their own privacy practices. LAN HTTP is unencrypted. Use trusted HTTPS
and restrict access to your devices. No third-party analytics service is
integrated into the relay.

## Retention and control

Clear history removes the in-memory history. Exit the app to discard it.
Use Trusted devices to revoke remembered phones, or Pause / revoke to invalidate
sessions. You can remove local app data from the ClipboardRelay folder in
Windows Local AppData after exiting. This also removes local settings,
credentials and certificates. Remove the corresponding trusted CA from your
phone if you no longer use it.

For privacy questions, use the repository's issue tracker without including
clipboard contents, credentials or other sensitive information.
