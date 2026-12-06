# Building

## Python server

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m app.server
```

Run tests with:

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

## Android app

The Android project uses a manual toolchain rather than Gradle:

- JDK 17 or newer.
- Android SDK platform 34.
- `aapt2`, `javac`, `d8`, `apksigner`, `zip`, and `jar` on `PATH`.
- `android.jar` at `$HOME/android-sdk/platforms/android-34/android.jar`, or set
  `ANDROID_HOME` to the SDK directory.

On Termux, the tools are available from the usual packages:

```bash
pkg install openjdk-21 aapt2 d8 apksigner zip unzip
```

### Signing

The signing key is private and is not in this repository. Keep
`android-native/ont-dashboard.jks` backed up offline in at least two places. If
it is lost, you cannot publish an update that installs over an existing app.

Export the passwords instead of putting them in a script:

```bash
cd android-native
export ONT_KEYSTORE_PASS='your-keystore-password'
export ONT_KEY_PASS='your-key-password'
sh build.sh
```

The script refuses to run if the passwords or key are missing. It does not
create a key with a default password.

Optional variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `ONT_KEYSTORE` | `android-native/ont-dashboard.jks` | Signing key path |
| `ONT_KEY_ALIAS` | `ont` | Key alias |
| `ONT_KEYSTORE_PASS` | required | Keystore password |
| `ONT_KEY_PASS` | required | Key password |
| `ANDROID_HOME` | `$HOME/android-sdk` | Android SDK location |
| `ROUTER_URL` | `http://192.168.100.1` | Default router address baked into the app |
| `RELEASE_DIR` | `Download/ONT-Dashboard/release-assets` | Where the APK is copied |

### Production build

```bash
sh build.sh
```

Output:

```
android-native/build/ONT-Dashboard-4.0.0.apk
```

The build regenerates `app/src/main/assets/` from the Flask template and static
files, compiles resources and Java, builds the DEX, signs the APK, verifies the
signature, and prints the SHA-256 hash.

### Demo build

```bash
sh build-demo.sh
```

Output:

```
android-native/build-demo/ONT-Dashboard-4.0.0-DEMO.apk
```

The demo uses the frozen `demo-snapshot-4.0.0/` assets and the `DemoBridge`.
It has no `INTERNET` permission and cannot contact a router. It is signed with
the same key but uses the separate package
`io.github.annusdpscpu.ontdashboard.demo`.

## Version bump

Update all of these together:

- `android-native/app/src/main/AndroidManifest.xml`: `versionCode` and
  `versionName`.
- `android-native/app/src/demo/AndroidManifest.xml`: `versionCode` and
  `versionName`.
- `android-native/build.sh`: `VERSION`.
- `android-native/build-demo.sh`: `VERSION` and `APK_NAME`.
- `app/server.py`: `APP_VERSION`.
- `app/static/app.js`: the fallback version string.
- `CHANGELOG.md` and the release notes.
- `demo-snapshot-<version>/` when the shared UI changes.

The Android `versionCode` must increase for every published APK.

## Release checklist

1. Run the Python tests.
2. Check that no secret, keystore, personal config, or real router data is in
   the tree.
3. Build the production APK and the demo APK.
4. Verify the package names, version code, and permissions with
   `aapt2 dump badging`.
5. Verify the signature and record the certificate SHA-256.
6. Generate `SHA256SUMS.txt`.
7. Create the GitHub release, attach the APKs and checksums, and include the
   disclaimer and supported-version note.
8. Keep the keystore offline in two secure locations.

Do not commit APKs to the source repository. Use release assets.
