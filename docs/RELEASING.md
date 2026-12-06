# Releasing

This checklist is for the public GitHub release. It assumes the source tree is
already committed and the working tree is clean.

## 1. Prepare

- Update the version in the Android manifests, build scripts, server, fallback
  JavaScript version, changelog, and release notes.
- Update the frozen demo snapshot if the shared UI changed.
- Run the tests:

  ```bash
  .venv/bin/python -m pytest -q
  ```

- Search for secrets and personal data:

  ```bash
  grep -RIn --exclude-dir=.venv --exclude-dir=build --exclude-dir=build-demo \
    --exclude='*.apk' -E 'password|passwd|secret|token|jks' .
  ```

  Review every match. Do not commit real credentials or router data.

## 2. Build

```bash
cd android-native
export ONT_KEYSTORE_PASS='...'
export ONT_KEY_PASS='...'
sh build.sh
sh build-demo.sh
```

## 3. Verify

```bash
aapt2 dump badging build/ONT-Dashboard-4.0.0.apk | head
aapt2 dump badging build-demo/ONT-Dashboard-4.0.0-DEMO.apk | head
apksigner verify --print-certs build/ONT-Dashboard-4.0.0.apk
apksigner verify --print-certs build-demo/ONT-Dashboard-4.0.0-DEMO.apk
sha256sum build/ONT-Dashboard-4.0.0.apk build-demo/ONT-Dashboard-4.0.0-DEMO.apk
```

Check:

- Production package: `io.github.annusdpscpu.ontdashboard`.
- Demo package: `io.github.annusdpscpu.ontdashboard.demo`.
- Version name: `4.0.0` / `4.0.0-demo`.
- Version code: `7`.
- Demo APK has no `android.permission.INTERNET`.
- Both APKs are signed with the expected certificate.

## 4. Publish on GitHub

- Create a tag, for example `v4.0.0`.
- Create a GitHub Release titled `ONT Dashboard 4.0.0`.
- Attach:
  - `ONT-Dashboard-4.0.0.apk`
  - `ONT-Dashboard-4.0.0-DEMO.apk`
  - `SHA256SUMS.txt`
  - `APK-CERTIFICATE.txt`
- Paste the short disclaimer and the checksum/fingerprint into the release
  notes.
- Do not commit APKs to the source repository.

## 5. Back up

- Keep the signing keystore offline in at least two secure places.
- Keep the release APKs and checksums with the source tag.
- Do not store keystore passwords in the repository, build scripts, or release
  notes.

## 6. After publishing

- Verify the downloaded release assets from a clean browser session.
- Install the APK on a test device.
- Confirm the demo APK cannot request the network.
- Announce only from the official repository.
