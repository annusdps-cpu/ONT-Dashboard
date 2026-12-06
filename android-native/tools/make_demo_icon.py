#!/usr/bin/env python3
"""Generate a distinct amber DEMO launcher icon at every legacy density."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "app" / "src" / "demo" / "res"

# 5x7 bitmap glyphs, one string per row.
FONT = {
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
}


def inside_round_rect(x: int, y: int, width: int, height: int, radius: int) -> bool:
    if x < 0 or y < 0 or x >= width or y >= height:
        return False
    cx = min(max(x, radius), width - 1 - radius)
    cy = min(max(y, radius), height - 1 - radius)
    return (x - cx) ** 2 + (y - cy) ** 2 <= radius ** 2


def chunk(kind: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + kind
        + data
        + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    )


def make_icon(size: int) -> bytes:
    scale = max(1, size // 48)
    radius = max(6, int(size * 0.22))
    border = max(1, scale)
    amber = (245, 158, 11, 255)
    amber_light = (251, 191, 36, 255)
    ink = (26, 18, 6, 255)
    transparent = (0, 0, 0, 0)

    pixels = [[transparent for _ in range(size)] for _ in range(size)]
    for y in range(size):
        for x in range(size):
            if not inside_round_rect(x, y, size, size, radius):
                continue
            edge = (
                not inside_round_rect(x - border, y, size, size, radius)
                or not inside_round_rect(x + border, y, size, size, radius)
                or not inside_round_rect(x, y - border, size, size, radius)
                or not inside_round_rect(x, y + border, size, size, radius)
            )
            if edge:
                pixels[y][x] = ink
            else:
                t = y / max(1, size - 1)
                pixels[y][x] = tuple(
                    round(amber_light[i] * (1 - t) + amber[i] * t) for i in range(3)
                ) + (255,)

    unit = max(1, size // 32)
    word = "DEMO"
    glyph_w = 5 * unit
    gap = unit
    total_w = len(word) * glyph_w + (len(word) - 1) * gap
    total_h = 7 * unit
    start_x = (size - total_w) // 2
    start_y = (size - total_h) // 2

    for index, letter in enumerate(word):
        gx = start_x + index * (glyph_w + gap)
        for row, bits in enumerate(FONT[letter]):
            for col, bit in enumerate(bits):
                if bit != "1":
                    continue
                for dy in range(unit):
                    for dx in range(unit):
                        x = gx + col * unit + dx
                        y = start_y + row * unit + dy
                        if 0 <= x < size and 0 <= y < size:
                            pixels[y][x] = ink

    raw = bytearray()
    for row in pixels:
        raw.append(0)
        for pixel in row:
            raw.extend(pixel)

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(
            b"IHDR",
            struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0),
        )
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )


DENSITIES = {
    "mdpi": 48,
    "hdpi": 72,
    "xhdpi": 96,
    "xxhdpi": 144,
    "xxxhdpi": 192,
}


def main() -> None:
    for density, size in DENSITIES.items():
        folder = RES / f"mipmap-{density}"
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / "ic_launcher.png"
        target.write_bytes(make_icon(size))
        print(f"wrote {target} ({size}x{size})")


if __name__ == "__main__":
    main()
