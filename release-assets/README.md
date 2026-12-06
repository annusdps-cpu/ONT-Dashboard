# Release assets

This folder contains binaries for the GitHub Release. **Do not commit the APKs
to the source repository.** Attach them to the release instead.

For 4.0.0:

- `ONT-Dashboard-4.0.0.apk` — production app, package
  `io.github.annusdpscpu.ontdashboard`.
- `ONT-Dashboard-4.0.0-DEMO.apk` — demo app, package
  `io.github.annusdpscpu.ontdashboard.demo`, no `INTERNET` permission.
- `SHA256SUMS.txt` — checksums.
- `APK-CERTIFICATE.txt` — signing certificate fingerprints.
- `RELEASE-NOTES-4.0.0.md` — release notes and warning text.

Verify a download before installing:

```bash
sha256sum -c SHA256SUMS.txt
apksigner verify --print-certs ONT-Dashboard-4.0.0.apk
```
