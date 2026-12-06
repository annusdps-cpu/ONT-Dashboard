# Artwork provenance

## Launcher and in-app mark

- Source file: `android-native/brand/router.png`.
- Subject: a generic blue rounded tile with a cyan router glyph. It does not
  depict a Huawei logo, a Huawei product render, or Huawei trade dress.
- Origin: the maintainer reports that the image was generated with Google
  Gemini from a prompt about a router project, then converted from JPG to SVG
  with an online Adobe conversion tool. The current repository source is a PNG
  rasterized from that artwork.
- Generated assets: `android-native/tools/make_brand_assets.py` derives the
  in-app logo, browser favicon, Apple touch icon, legacy launcher icons,
  adaptive-icon foreground/background layers, the monochrome notification icon,
  and the demo badge.
- The demo icon is the same artwork with an amber **DEMO** badge.

No Huawei logo or marketing render is intentionally included. The model name
appears in text only to describe compatibility.

## Rights note

Copyright in purely AI-generated images is unsettled in several jurisdictions,
including Pakistan. The project can use the artwork, but it may not be able to
claim exclusive copyright over it. The Gemini and Adobe terms of service also
apply to the generation and conversion steps.

For a future release, a simple original icon drawn by the maintainer, or an icon
from a permissively licensed set with a recorded license, would remove this
ambiguity. If the icon is replaced, update this file and the generated assets.

## Reproducing the assets

From `android-native/`:

```bash
python3 tools/make_brand_assets.py
python3 tools/make_demo_icon.py
```

The scripts require Pillow. They write into `app/static/`, the Android resource
directories, and a preview sheet in the temporary directory.

## Screenshots

Use the demo build for public screenshots. It contains fictional devices and
Wi-Fi networks. Do not publish screenshots from a real router without redacting
MAC addresses, SSIDs, serial numbers, public IP addresses, and any other
personal or network-identifying data.
