# Security policy

## Supported versions

Security fixes are provided for the latest public release. Older builds may
remain available for historical reference, but they are not supported.

## Reporting a vulnerability

Please do not open a public issue for a security problem. Use GitHub's private
vulnerability reporting for the repository, or contact the maintainer through
the repository's private security advisory feature.

Include:

- The affected version and package name.
- Steps to reproduce, using synthetic data where possible.
- The impact you believe the issue has.
- Any suggested fix.

Never include a real router password, Wi-Fi password, MAC address, serial
number, public IP address, or raw router page in a report. Redact or replace
those values.

## Scope

In scope:

- Credential leakage or unintended persistence.
- Authentication, session, CSRF, or origin-check bypasses.
- A way to make a block, unblock, Wi-Fi change, or restart happen without the
  documented confirmation.
- A way to block the router or the phone running the app.
- A way to exceed the router's filter limits or leave a partial write.
- A way to make the app contact an unintended host or exfiltrate data.
- Unsafe defaults in the Android build or release process.

Out of scope:

- Attacks that require a rooted phone, a compromised operating system, or
  physical access to an unlocked device.
- Vulnerabilities in the router's own firmware or web interface.
- The router's use of plain HTTP on the LAN. This is a hardware limitation; do
  not use the dashboard over an untrusted network.
- Social engineering, denial of service against the router, or attacks on
  networks you do not own.
- Reports that require publishing real credentials or personal router data.

## Security model in brief

- Router credentials are held in memory for the dashboard session.
- The Android app can store the password only in an opt-in encrypted vault. The
  AES-GCM key is non-exportable and held by the Android keystore. The vault is
  not cryptographically auth-bound; the app asks for biometrics or the phone
  PIN before using it, but the key itself is not tied to that authentication.
- The regular Wi-Fi list never contains passphrases. Revealing one is a separate
  action and is never cached.
- Mutating HTTP requests require a CSRF token.
- Login attempts are throttled locally, matching the router's three-attempt,
  60-second lockout.
- Diagnostics are redacted. MAC addresses are masked, and only the last 20
  actions are kept locally.
- Screenshots and recent-app previews are blocked on Android so a revealed
  Wi-Fi password does not linger in the task switcher.

## Safe testing

Test only on a router you own or are authorized to manage. Do not run automated
blocking or restart tests against a network carrying someone else's traffic. Use
the demo build for UI testing; it has no `INTERNET` permission.
