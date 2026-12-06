# ONT Dashboard 4.0.0

First public release. This is an independent, unofficial project and is not
affiliated with, endorsed by, or sponsored by Huawei.

## What changed

- New neutral Android package: `io.github.annusdpscpu.ontdashboard`.
- The demo package is `io.github.annusdpscpu.ontdashboard.demo`.
- Version code 7.
- Public source, MIT license, disclaimer, trademark notes, privacy policy,
  security policy, contributing guide, and build/release documentation.
- Signing passwords were removed from the build scripts; builds now require
  environment variables.
- The 3.4.1 safety behavior is unchanged.

## Install

The production APK installs as a new app because the package name changed. It
can be installed next to the personal 3.4.1 build. Settings and the encrypted
vault do not transfer across package names.

The demo APK has no `INTERNET` permission and cannot contact a router.

## Verify before installing

```text
SHA-256 production:
a98098b80fc30c7357eb0ea270d410610fe36be0d73857702dd529e675a3e243

SHA-256 demo:
214afbf30f7ccb6dcc41f1bbc3ce077cd34c9e5d6690b8e777c3d9925c4004de

Signing certificate SHA-256:
84b45c4eb4ebb22f158c87897afe92438cbd002f4e67bff4b23a259b23f4c694
```

## Warning

This software is provided “as is”, without warranty of any kind. Router changes
can disconnect devices, interrupt service, or require a factory reset. Use it
only on a router you own or are authorized to manage. Modified builds and forks
are not official and are not supported.

Huawei, EchoLife, and HS8145C5 are trademarks of Huawei Technologies Co., Ltd.
They are used only to describe compatibility.
