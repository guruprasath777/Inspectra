"""
Generate a synthetic inspection frame — a fixture for the web console.

There is no camera and no dataset on a fresh checkout, which makes the UI
impossible to exercise: no image means no ROI crops, no overlay scaling, no
"stored source" flow. This writes a fake part into data/images so all of
that can be driven before any real hardware is wired up.

It draws a flat stand-in shape in every zone of a product, on a canvas the
size of that product's reference image, so the zone boxes line up with the
console's overlay.

It is deliberately stdlib-only (zlib + struct are enough to emit a PNG), so
it runs on a bare interpreter alongside api/server.py at Tier 0.

    python capture/make_test_frame.py                        # one good frame, first product
    python capture/make_test_frame.py --product P01 --missing J17
    python capture/make_test_frame.py --swap J05=C04 --name bad_01

This is a DEV FIXTURE, not training data — don't annotate these.
"""

from __future__ import annotations

import argparse
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import settings  # noqa: E402
from config.catalog import get_product  # noqa: E402

RGB = tuple[int, int, int]

BACKDROP: RGB = (38, 42, 50)
PART: RGB = (96, 102, 112)
PART_EDGE: RGB = (140, 148, 160)

# One colour per component category so zones are visually distinguishable.
CATEGORY_COLOURS: dict[str, RGB] = {
    "screw": (198, 168, 92),
    "bolt": (196, 202, 210),
    "nut": (150, 158, 172),
    "spring": (120, 170, 190),
    "pin": (190, 130, 110),
    "knob": (72, 76, 86),
    "lever": (72, 76, 86),
    "clamp": (64, 68, 78),
    "ball_head": (64, 68, 78),
    "rod": (206, 210, 216),
    "handle": (206, 210, 216),
    "label": (232, 232, 232),
}


class Canvas:
    """Minimal RGB raster with just the primitives this fixture needs."""

    def __init__(self, width: int, height: int, fill: RGB):
        self.width = width
        self.height = height
        self.pixels = bytearray(bytes(fill) * (width * height))

    def _set(self, x: int, y: int, colour: RGB) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            offset = (y * self.width + x) * 3
            self.pixels[offset : offset + 3] = bytes(colour)

    def rect(self, x: int, y: int, w: int, h: int, colour: RGB) -> None:
        for row in range(max(0, y), min(self.height, y + h)):
            start = (row * self.width + max(0, x)) * 3
            end = (row * self.width + min(self.width, x + w)) * 3
            if end > start:
                self.pixels[start:end] = bytes(colour) * ((end - start) // 3)

    def outline(self, x: int, y: int, w: int, h: int, colour: RGB, thickness: int = 3) -> None:
        self.rect(x, y, w, thickness, colour)
        self.rect(x, y + h - thickness, w, thickness, colour)
        self.rect(x, y, thickness, h, colour)
        self.rect(x + w - thickness, y, thickness, h, colour)

    def disc(self, cx: int, cy: int, radius: int, colour: RGB) -> None:
        r2 = radius * radius
        for dy in range(-radius, radius + 1):
            span = int((r2 - dy * dy) ** 0.5)
            self.rect(cx - span, cy + dy, span * 2, 1, colour)

    def ring(self, cx: int, cy: int, outer: int, inner: int, colour: RGB) -> None:
        o2, i2 = outer * outer, inner * inner
        for dy in range(-outer, outer + 1):
            for dx in range(-outer, outer + 1):
                d2 = dx * dx + dy * dy
                if i2 <= d2 <= o2:
                    self._set(cx + dx, cy + dy, colour)

    def write_png(self, path: Path) -> None:
        raw = bytearray()
        stride = self.width * 3
        for row in range(self.height):
            raw.append(0)  # filter type 0 (None)
            raw += self.pixels[row * stride : (row + 1) * stride]

        def chunk(tag: bytes, payload: bytes) -> bytes:
            body = tag + payload
            return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body))

        header = struct.pack(">IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0)
        png = (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
            + chunk(b"IEND", b"")
        )
        path.write_bytes(png)


def draw_component(canvas: Canvas, category: str, x: int, y: int, w: int, h: int) -> None:
    """A recognisable stand-in for one component, filling most of its zone box."""
    colour = CATEGORY_COLOURS.get(category, (200, 200, 200))
    cx, cy = x + w // 2, y + h // 2
    size = max(4, int(min(w, h) * 0.7))
    if category in ("screw", "bolt"):
        canvas.disc(cx, cy, size // 2, colour)
        canvas.rect(cx - size // 2, cy - size // 12, size, max(1, size // 6), (60, 54, 40))
    elif category == "nut":
        canvas.ring(cx, cy, size // 2, size // 4, colour)
    elif category == "spring":
        # Coils across the long side of the zone.
        pitch = max(4, min(w, h) // 3)
        if h >= w:
            for row in range(y + pitch // 2, y + h - pitch // 2, pitch):
                canvas.rect(x + w // 6, row, w * 2 // 3, max(2, pitch // 3), colour)
        else:
            for col in range(x + pitch // 2, x + w - pitch // 2, pitch):
                canvas.rect(col, y + h // 6, max(2, pitch // 3), h * 2 // 3, colour)
    elif category == "label":
        for line in range(3):
            canvas.rect(x + w // 5, y + h // 6 + line * (h // 4), w * 3 // 5, max(2, h // 12), colour)
    elif category in ("rod", "handle"):
        if h >= w:
            canvas.rect(cx - max(2, w // 8), y + h // 10, max(4, w // 4), h * 4 // 5, colour)
        else:
            canvas.rect(x + w // 10, cy - max(2, h // 8), w * 4 // 5, max(4, h // 4), colour)
    elif category in ("knob", "lever", "clamp", "ball_head"):
        canvas.rect(x + w // 6, y + h // 6, w * 2 // 3, h * 2 // 3, colour)
        canvas.outline(x + w // 6, y + h // 6, w * 2 // 3, h * 2 // 3, PART_EDGE, max(1, min(w, h) // 20))
    else:  # pin and anything unrecognised
        canvas.rect(cx - size // 8, cy - size // 2, max(2, size // 4), size, colour)
        canvas.disc(cx, cy - size // 2, max(2, size // 5), colour)


def build(product, missing: set[str], swap: dict[str, str]) -> Canvas:
    width, height = product.reference_resolution
    canvas = Canvas(width, height, BACKDROP)

    # A "part" plate covering the zones, so crops look like they came off a
    # real fixture rather than floating in space.
    zones = list(product.zones.values())
    xs = [z.x for z in zones] + [z.x + z.w for z in zones]
    ys = [z.y for z in zones] + [z.y + z.h for z in zones]
    pad = 80
    px, py = max(0, min(xs) - pad), max(0, min(ys) - pad)
    pw, ph = min(width, max(xs) + pad) - px, min(height, max(ys) + pad) - py
    canvas.rect(px, py, pw, ph, PART)
    canvas.outline(px, py, pw, ph, PART_EDGE, 5)

    for zone in zones:
        if zone.id in missing:
            continue
        component = product.components[swap.get(zone.id, zone.component_id)]
        draw_component(canvas, component.category, zone.x, zone.y, zone.w, zone.h)

    return canvas


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--product", default=None, help="product id from config/products/ (default: the first)")
    parser.add_argument("--name", default="test_frame", help="output filename stem")
    parser.add_argument("--missing", nargs="*", default=[], metavar="ZONE", help="zones to leave empty")
    parser.add_argument(
        "--swap",
        nargs="*",
        default=[],
        metavar="ZONE=COMPONENT_ID",
        help="put another component in a zone, e.g. J05=C04",
    )
    args = parser.parse_args()

    try:
        product = get_product(args.product)
    except KeyError as exc:
        parser.error(exc.args[0])

    swap: dict[str, str] = {}
    for pair in args.swap:
        zone_id, _, component_id = pair.partition("=")
        if not component_id:
            parser.error(f"--swap expects ZONE=COMPONENT_ID, got {pair!r}")
        if component_id not in product.components:
            parser.error(f"unknown component {component_id} for product {product.id}")
        swap[zone_id] = component_id

    unknown = (set(args.missing) | set(swap)) - set(product.zones)
    if unknown:
        parser.error(f"unknown zone(s) for product {product.id}: {', '.join(sorted(unknown))}")

    canvas = build(product, set(args.missing), swap)
    settings.IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    out = settings.IMAGES_DIR / f"{args.name}.png"
    canvas.write_png(out)
    print(f"Wrote {out}  ({out.stat().st_size / 1024:.0f} KB, {canvas.width}x{canvas.height}, {product.name})")


if __name__ == "__main__":
    main()
