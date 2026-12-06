#!/usr/bin/env python3
"""Derive every brand asset from the single approved router.png artwork.

The source is a 1024x1024 opaque PNG: a blue rounded tile with a cyan router
glyph and white outside the tile.  There is no SVG or transparent master, so
this script:

* clips the tile to a transparent rounded square for the in-app mark;
* extracts the cyan glyph for adaptive-icon foregrounds and the monochrome
  notification icon;
* builds legacy launcher icons, adaptive layers and a demo icon with a badge;
* writes the web favicon and a preview sheet.

Run from the repository root or let the Android build scripts call it.
"""

from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SOURCE = ROOT / "brand" / "router.png"

# Densities used by Android: mdpi, hdpi, xhdpi, xxhdpi, xxxhdpi.
DENSITIES = {
    "mdpi": 1.0,
    "hdpi": 1.5,
    "xhdpi": 2.0,
    "xxhdpi": 3.0,
    "xxxhdpi": 4.0,
}

# The tile fills the source image; its corners are rounded with a radius of
# roughly 22% of the edge.  Keep a tiny inset so antialiasing never shows a
# white fringe.
TILE_RADIUS_RATIO = 0.218
TILE_INSET = 1

# Colours sampled from the approved artwork.
TILE_TOP = (12, 90, 162, 255)
TILE_BOTTOM = (3, 47, 120, 255)
GLYPH_CYAN = (25, 222, 238, 255)
BADGE_AMBER = (251, 191, 36, 255)
BADGE_INK = (45, 29, 0, 255)


def _resize(image: Image.Image, size: int) -> Image.Image:
    return image.resize((size, size), Image.Resampling.LANCZOS)


def _tile_mask(size: int, radius_ratio: float = TILE_RADIUS_RATIO) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    inset = max(0, round(size * TILE_INSET / 1024))
    radius = max(1, round(size * radius_ratio))
    draw.rounded_rectangle(
        (inset, inset, size - 1 - inset, size - 1 - inset),
        radius=radius,
        fill=255,
    )
    return mask


def load_source(path: Path) -> Image.Image:
    image = Image.open(path).convert("RGBA")
    if image.width != image.height:
        side = min(image.width, image.height)
        left = (image.width - side) // 2
        top = (image.height - side) // 2
        image = image.crop((left, top, left + side, top + side))
    return image


def make_mark(source: Image.Image, size: int) -> Image.Image:
    """The blue rounded tile with transparent corners, for the in-app mark."""
    base = _resize(source, size)
    base.putalpha(_tile_mask(size))
    return base


def _glyph_alpha(source: Image.Image) -> Image.Image:
    """Extract the cyan glyph as a white/alpha mask.

    The background is blue with a green channel around 45-95.  The glyph is
    cyan with a green channel around 220-255, so a green-channel ramp cleanly
    separates the two without depending on the gradient behind it.
    """
    rgba = source.convert("RGBA")
    alpha = Image.new("L", rgba.size, 0)
    source_pixels = rgba.load()
    alpha_pixels = alpha.load()
    width, height = rgba.size
    for y in range(height):
        for x in range(width):
            r, g, b, _a = source_pixels[x, y]
            if g < 120 or b < 150 or g < r + 60:
                continue
            value = int(max(0, min(255, (g - 105) * 255 / 135)))
            if value:
                alpha_pixels[x, y] = value
    return alpha


def make_glyph(source: Image.Image, size: int, color: tuple[int, int, int, int]) -> Image.Image:
    alpha = _glyph_alpha(source)
    glyph = Image.new("RGBA", source.size, color[:3] + (0,))
    glyph.putalpha(alpha)
    bbox = alpha.getbbox()
    if bbox:
        glyph = glyph.crop(bbox)
        alpha = alpha.crop(bbox)
    # Fit inside 62% of the canvas (the adaptive-icon safe zone is 66/108).
    target = max(1, round(size * 0.62))
    ratio = min(target / glyph.width, target / glyph.height)
    new_size = (max(1, round(glyph.width * ratio)), max(1, round(glyph.height * ratio)))
    glyph = glyph.resize(new_size, Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.alpha_composite(
        glyph,
        ((size - glyph.width) // 2, (size - glyph.height) // 2),
    )
    return canvas


def make_adaptive_background(size: int) -> Image.Image:
    image = Image.new("RGBA", (size, size), TILE_TOP)
    draw = ImageDraw.Draw(image)
    for y in range(size):
        blend = y / max(1, size - 1)
        colour = tuple(
            round(TILE_TOP[i] * (1 - blend) + TILE_BOTTOM[i] * blend)
            for i in range(4)
        )
        draw.line((0, y, size, y), fill=colour)
    return image


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/system/fonts/Roboto-Bold.ttf",
        "/system/fonts/Roboto-Regular.ttf",
        "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


def add_demo_badge(image: Image.Image, compact: bool = False) -> Image.Image:
    """Draw an amber DEMO badge across the lower part of an icon."""
    result = image.copy()
    width, height = result.size
    bar_height = max(14, round(height * (0.16 if compact else 0.2)))
    top = round(height * 0.71) if compact else height - bar_height
    draw = ImageDraw.Draw(result)
    draw.rectangle((0, top, width, top + bar_height), fill=BADGE_AMBER)
    text = "DEMO"
    font = _font(max(10, round(bar_height * 0.66)))
    box = draw.textbbox((0, 0), text, font=font)
    text_width = box[2] - box[0]
    text_height = box[3] - box[1]
    draw.text(
        ((width - text_width) / 2, top + (bar_height - text_height) / 2 - box[1]),
        text,
        font=font,
        fill=BADGE_INK,
    )
    return result


def write_png(image: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, "PNG", optimize=True)


def build(source_path: Path) -> None:
    source = load_source(source_path)
    mark_1024 = make_mark(source, 1024)

    static = ROOT.parent / "app" / "static"
    write_png(_resize(mark_1024, 512), static / "logo.png")
    write_png(_resize(mark_1024, 64), static / "favicon.png")
    write_png(_resize(mark_1024, 180), static / "apple-touch-icon.png")

    main_res = ROOT / "app" / "src" / "main" / "res"
    demo_res = ROOT / "app" / "src" / "demo" / "res"

    for density, scale in DENSITIES.items():
        legacy = round(48 * scale)
        adaptive = round(108 * scale)
        notification = round(24 * scale)

        mark = _resize(mark_1024, legacy)
        write_png(mark, main_res / f"mipmap-{density}" / "ic_launcher.png")
        write_png(
            add_demo_badge(mark),
            demo_res / f"mipmap-{density}" / "ic_launcher.png",
        )

        glyph = make_glyph(source, adaptive, GLYPH_CYAN)
        write_png(
            glyph,
            main_res / f"mipmap-{density}" / "ic_launcher_foreground.png",
        )
        write_png(
            add_demo_badge(glyph, compact=True),
            demo_res / f"mipmap-{density}" / "ic_launcher_foreground.png",
        )

        background = make_adaptive_background(adaptive)
        write_png(
            background,
            main_res / f"mipmap-{density}" / "ic_launcher_background.png",
        )
        write_png(
            background,
            demo_res / f"mipmap-{density}" / "ic_launcher_background.png",
        )

        mono = make_glyph(source, notification, (255, 255, 255, 255))
        write_png(mono, main_res / f"drawable-{density}" / "ic_notification.png")

    for res in (main_res, demo_res):
        anydpi = res / "mipmap-anydpi-v26"
        anydpi.mkdir(parents=True, exist_ok=True)
        (anydpi / "ic_launcher.xml").write_text(
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
            '    <background android:drawable="@mipmap/ic_launcher_background" />\n'
            '    <foreground android:drawable="@mipmap/ic_launcher_foreground" />\n'
            "</adaptive-icon>\n",
            encoding="utf-8",
        )
        (anydpi / "ic_launcher_round.xml").write_text(
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
            '    <background android:drawable="@mipmap/ic_launcher_background" />\n'
            '    <foreground android:drawable="@mipmap/ic_launcher_foreground" />\n'
            "</adaptive-icon>\n",
            encoding="utf-8",
        )

    # A preview sheet for review before the assets are wired into the UI.
    preview = Image.new("RGBA", (900, 520), (244, 247, 249, 255))
    draw = ImageDraw.Draw(preview)
    draw.text((28, 22), "Brand assets derived from router.png", font=_font(22), fill=(20, 33, 43, 255))
    items = [
        ("In-app mark", _resize(mark_1024, 160)),
        ("Legacy icon", _resize(mark_1024, 160)),
        ("Adaptive composition", None),
        ("Notification (dark)", make_glyph(source, 120, (255, 255, 255, 255))),
        ("Demo icon", add_demo_badge(_resize(mark_1024, 160))),
    ]
    x = 28
    for label, image in items:
        draw.text((x, 72), label, font=_font(14), fill=(91, 107, 120, 255))
        if image is None:
            tile = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
            mask = Image.new("L", (160, 160), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, 159, 159), fill=255)
            bg = _resize(make_adaptive_background(432), 160)
            fg = _resize(make_glyph(source, 432, GLYPH_CYAN), 160)
            tile.alpha_composite(bg)
            tile.alpha_composite(fg)
            tile.putalpha(mask)
            image = tile
        preview.alpha_composite(image, (x, 100))
        x += 172
    dark = Image.new("RGBA", (900, 90), (7, 11, 16, 255))
    dark.alpha_composite(make_glyph(source, 56, (255, 255, 255, 255)), (28, 17))
    dark.alpha_composite(_resize(mark_1024, 56), (100, 17))
    preview.alpha_composite(dark, (0, 300))
    draw.text((28, 410), "The notification mark is white/alpha and is tinted by Android.", font=_font(14), fill=(91, 107, 120, 255))
    preview_path = Path(tempfile.gettempdir()) / "ont-dashboard-brand-preview.png"
    preview_path.parent.mkdir(parents=True, exist_ok=True)
    preview.convert("RGB").save(preview_path, "PNG")
    print(f"Preview: {preview_path}")
    print(f"Assets written under {main_res} and {demo_res}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path, default=DEFAULT_SOURCE)
    args = parser.parse_args()
    if not args.source.exists():
        raise SystemExit(f"Brand source not found: {args.source}")
    build(args.source)


if __name__ == "__main__":
    main()
