# Privacy

ONT Dashboard is a local tool. It does not include analytics, telemetry,
advertising, crash reporting, or third-party network requests.

## What stays on your device

- The router address and appearance preference.
- Display preferences, local device labels, filter verification times, and the
  last 20 local actions.
- The optional encrypted biometric vault, if you enable it.

These values are stored in the app's private preferences or in the browser's
local storage for the Python version. Clearing app data or using **Data &
reset** removes them from the app.

## Router credentials

- The router username and password are kept in memory for the dashboard session.
- They are discarded when you sign out, when the app process ends, or after the
  idle timeout.
- The password is written to disk only if you explicitly enable the encrypted
  biometric vault.
- The vault uses an AES-GCM key held by the Android keystore. The key is not
  exportable. The vault is not cryptographically auth-bound; the app requires a
  biometric or phone-PIN unlock before using it, but the key itself is not tied
  to that authentication.
- Changing the router address or clearing app data removes the vault. Signing
  out does not remove it.

## Router data

The app reads the same pages as the router's web interface: device lists,
Wi-Fi settings, system status, and MAC-filter pages. It sends only the requests
needed to display those pages or to perform an action you confirm. It does not
upload router data anywhere.

Diagnostics are redacted. MAC addresses are masked, and raw router pages,
passwords, and tokens are not included. Only the last 20 actions are kept
locally.

## Permissions

- `INTERNET` and `ACCESS_NETWORK_STATE`: contact the router on your LAN.
- `POST_NOTIFICATIONS` (Android 13+): optional restart-ready notification.
- `USE_BIOMETRIC`: optional vault unlock with biometrics or the phone PIN.

The demo build has no `INTERNET` permission.

## Children

The app is not directed at children and does not knowingly collect personal
information from anyone.

## Changes

If the app's data practices change, this document and the release notes will be
updated before the change is published.
