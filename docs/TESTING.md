# Testing

## Python tests

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q
```

The suite covers:

- Router page parsing and normalized data.
- Login throttling and session behavior.
- CSRF enforcement.
- Router-address validation and reset.
- Wi-Fi update and reveal behavior.
- MAC-filter preflight, blocking, unblocking, and read-back verification.
- The index page and static asset routes.

The tests use synthetic fixtures under `tests/fixtures/` and a fake router
client. They do not contact a real router.

## JavaScript and CSS

The project has no npm dependency. The web assets are plain files. A syntax
check with any available JavaScript parser is useful, but the Android build is
the final check because it bundles the same files into the APK.

At minimum, confirm the template placeholders are resolved and the generated
assets exist:

```bash
grep -R "{{" android-native/app/src/main/assets/ || true
```

The `build.sh` script fails if the template or asset copy is incomplete.

## Android helper checks

After a production build:

```bash
cd android-native
sh tools/run-java-check.sh
```

This compiles `JavaHttpCheck` against the built classes and runs a mock router
on localhost. It exercises the Java HTTP path without touching a real router.

Other desktop checks in `android-native/tools/` can be run manually:

- `JavaFixtureCheck` — parser checks against `tests/fixtures/`.
- `JavaFormCheck` — form encoding checks.
- `JavaRealPageCheck` — parser checks against saved real page shapes.

The demo bridge is covered by the Android build and manual demo checklist; it
does not need a separate desktop harness.

## Manual on-device checklist

Use the demo build for UI checks and a router you own for live checks.

- Install over the previous package or as a new package.
- Sign in with the correct router account.
- Confirm the three-step login progress and the slow-router state.
- Confirm a failed login shows a normal error without credentials.
- Enable the biometric vault, close the app, and unlock with biometrics and the
  phone PIN.
- Confirm the vault does not appear when the router address changes.
- Show and hide a Wi-Fi password; confirm the normal list does not contain it.
- Change a Wi-Fi name or password on a test network, then read it back.
- Block a test device, confirm both filters, unblock it, and confirm every row
  is removed.
- Confirm the app refuses to block the router and the phone.
- Confirm Repair adds only missing rows and never unblocks.
- Confirm a restart shows the countdown and posts the notification after 60
  seconds when permission is granted.
- Deny notification permission and confirm the in-app countdown still works.
- Use Data & reset and confirm it signs out, clears local data, and resets the
  address without touching the router.

## Release verification

```bash
apksigner verify --print-certs ONT-Dashboard-4.0.0.apk
aapt2 dump badging ONT-Dashboard-4.0.0.apk | head
sha256sum ONT-Dashboard-4.0.0.apk
```

The demo APK must not request `android.permission.INTERNET`. The production APK
must request it for LAN access.
