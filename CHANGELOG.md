# Changelog

## 4.0.0 — 2026-12-05

First public source release.

- Changed the Android package from `com.huawei.ontdashboard` to the neutral
  `io.github.annusdpscpu.ontdashboard`. The demo package is
  `io.github.annusdpscpu.ontdashboard.demo`.
- Bumped the Android version code to 7.
- Added public project documentation, MIT license, disclaimer, trademark notes,
  privacy policy, security policy, and contributing guide.
- Added a build guide and release checklist.
- Moved signing passwords out of the build scripts; builds now require
  environment variables.
- Added a frozen 4.0.0 demo snapshot and refreshed the demo assets.
- Kept the 3.4.1 safety behavior unchanged.

## 3.4.1 — 2026-12-05

- Fixed a biometric setup crash by declaring `USE_BIOMETRIC` and guarding
  `BiometricManager.canAuthenticate()` so the phone-PIN fallback works.
- Kept version code 6.
- On-device validation passed for login progress, biometric unlock, restart
  countdown, and the restart notification.

## 3.4.0 — 2026-12-05

- Added compact three-step login progress and a slow-router wait state.
- Added a biometric unlock toggle with phone-PIN fallback.
- Improved restart countdown placement and notification handling.
- Kept the same router safety rules as 3.3.0.

## 3.3.0 — 2026-12-05

- Added the four-tab layout and the read-only Router tab.
- Moved editable preferences into Settings.
- Added the Light theme and early theme application.
- Added the destructive Data & reset section.
- Added notification permission handling and the 90-second restart countdown.
