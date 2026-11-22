#!/usr/bin/env python3
"""Generate the deterministic CryptaLoom desktop icon set without Pillow.

The mark is a compass rose inside a shield-like rounded square. Drawing at 3x
and box-downsampling gives clean edges with only the standard library.
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ICON_DIR = ROOT / "apps" / "desktop" / "assets"
SIZES = (1024, 512, 256, 128, 64, 48, 32, 16)
SUPERSAMPLE = 3


def _rgba(hex_color: str) -> tuple[int, int, int, int]:
    value = hex_color.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16), 255


BACKGROUND = _rgba("#071827")
SHIELD = _rgba("#0d3049")
RING = _rgba("#28c7d4")
ACCENT = _rgba("#7ce7ef")
WHITE = _rgba("#f3fbff")
SHADOW = _rgba("#04111d")


def _rounded_rect(x: int, y: int, size: int, radius: int) -> bool:
    cx = min(max(x, radius), size - 1 - radius)
    cy = min(max(y, radius), size - 1 - radius)
    return (x - cx) ** 2 + (y - cy) ** 2 <= radius**2


def _inside_triangle(
    px: float,
    py: float,
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
) -> bool:
    def sign(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
        return (a[0] - c[0]) * (b[1] - c[1]) - (b[0] - c[0]) * (a[1] - c[1])

    point = (px, py)
    d1 = sign(point, p1, p2)
    d2 = sign(point, p2, p3)
    d3 = sign(point, p3, p1)
    has_neg = d1 < 0 or d2 < 0 or d3 < 0
    has_pos = d1 > 0 or d2 > 0 or d3 > 0
    return not (has_neg and has_pos)


def _pixel(x: int, y: int, size: int) -> tuple[int, int, int, int]:
    cx = cy = size / 2
    nx, ny = (x - cx) / (size / 2), (y - cy) / (size / 2)
    radius = math.hypot(nx, ny)

    if radius > 1.02:
        return 0, 0, 0, 0
    if radius > 0.94:
        return SHADOW
    if radius > 0.86:
        return RING
    if radius > 0.72:
        return SHIELD
    if 0.035 < radius < 0.11:
        return RING

    # Compass star: four elongated points with a bright north point.
    angle = math.atan2(ny, nx)
    sector = (angle + math.pi / 2) % (2 * math.pi)
    if min(sector, 2 * math.pi - sector) < 0.32 and radius < 0.62:
        width = 0.09 * (1 - radius / 0.7)
        if abs(nx * math.cos(angle) + ny * math.sin(angle)) < width:
            return ACCENT if ny < 0 else WHITE
    if abs(abs(nx) - abs(ny)) < 0.055 and radius < 0.58:
        return WHITE

    if _inside_triangle(nx, ny, (-0.56, 0.56), (0.0, -0.50), (0.56, 0.56)) and radius < 0.50:
        return _rgba("#0a2234")
    if radius < 0.045:
        return ACCENT
    return BACKGROUND


def _render(size: int) -> list[list[tuple[int, int, int, int]]]:
    big = size * SUPERSAMPLE
    pixels = [[_pixel(x, y, big) for x in range(big)] for y in range(big)]
    output = [[(0, 0, 0, 0) for _ in range(size)] for _ in range(size)]
    count = SUPERSAMPLE * SUPERSAMPLE
    for y in range(size):
        for x in range(size):
            values = [
                pixels[y * SUPERSAMPLE + dy][x * SUPERSAMPLE + dx]
                for dy in range(SUPERSAMPLE)
                for dx in range(SUPERSAMPLE)
            ]
            output[y][x] = tuple(
                sum(value[channel] for value in values) // count for channel in range(4)
            )
    return output


def _png(pixels: list[list[tuple[int, int, int, int]]]) -> bytes:
    size = len(pixels)
    raw = b"".join(b"\x00" + b"".join(bytes(pixel) for pixel in row) for row in pixels)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def _write_ico(paths: list[tuple[int, bytes]]) -> None:
    count = len(paths)
    header = struct.pack("<HHH", 0, 1, count)
    offset = 6 + 16 * count
    entries = []
    images = []
    for size, data in paths:
        width = 0 if size >= 256 else size
        entries.append(struct.pack("<BBBBHHII", width, width, 0, 0, 1, 32, len(data), offset))
        images.append(data)
        offset += len(data)
    (ICON_DIR / "icon.ico").write_bytes(header + b"".join(entries) + b"".join(images))


def main() -> None:
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    generated: dict[int, bytes] = {}
    for size in SIZES:
        data = _png(_render(size))
        generated[size] = data
        (ICON_DIR / f"{size}x{size}.png").write_bytes(data)
    (ICON_DIR / "icon.png").write_bytes(generated[1024])
    (ICON_DIR / "icon-512.png").write_bytes(generated[512])
    _write_ico([(size, generated[size]) for size in (256, 128, 64, 48, 32, 16)])
    print(f"wrote {len(SIZES) + 3} icon files to {ICON_DIR}")


if __name__ == "__main__":
    main()
