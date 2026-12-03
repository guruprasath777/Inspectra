"""
Product catalogue — Steps 1 and 2 of the plan (docs/PLAN.md), one entry per product.

Each product is a JSON file in config/products/. It holds the component
checklist (§7), the inspection zones (§3, §13) and the component each zone
expects (Step 2):

    {
      "id": "P01",
      "name": "Brolaviya tripod",
      "description": "...",
      "reference_image": "ref_0001.jpg",
      "reference_resolution": [1844, 4096],
      "view_box": [0, 1080, 1844, 2480],
      "match_on": "variant",
      "components": [
        {"id": "C01", "name": "Top joint pivot bolt, upper", "category": "bolt", "variant": "bolt_A"}
      ],
      "zones": [
        {"id": "J01", "location": "Top joint, upper", "component": "C01", "box": [1045, 1218, 60, 60]}
      ]
    }

  reference_image       a file in data/images; zone boxes are in its pixels
  reference_resolution  that image's width and height
  view_box              optional x, y, w, h — the part of the frame worth showing
  match_on              "variant" or "category" (see config/components.py)
  mode                  optional: "zones" (the default, above) or "count"
  accept_confidence     optional, 0-1: how sure the detector must be for a part to count, for this
                        product's own model; default settings.MIN_ACCEPT_CONFIDENCE

A "count" product is checked by how many of each part the detector finds anywhere in the
frame, not part by part in fixed boxes, so it needs no fixture and no zones. It lists what
to count instead:

    {
      "id": "P02",
      "mode": "count",
      "components": [{"id": "C01", "name": "Back-plate screw", "category": "screw", "variant": "screw"}],
      "counts": [{"component": "C01", "expected": 4, "location": "Back plate, one in each corner"}]
    }

  counts                component id -> how many must be visible; "zones" may be left out

JSON rather than Python, so a product can be added or corrected without
touching code, and parsed with the stdlib so the API reads it on a bare
interpreter (Tier 0). Files are re-read when they change, so an edit shows up
in the console without restarting the server.

A file that fails to parse is reported rather than fatal: the other products
still load, and the console shows what is wrong with the broken one.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from config import settings
from config.components import MATCH_LEVELS, Component

PRODUCTS_DIR = Path(__file__).resolve().parent / "products"


MODES = ("zones", "count")


class ProductError(ValueError):
    """A product definition is structurally broken and cannot be used."""


@dataclass(frozen=True)
class Zone:
    id: str            # e.g. "J01"
    x: int
    y: int
    w: int
    h: int
    component_id: str  # the component this zone expects
    location: str = ""  # where it is on the part, e.g. "Top joint, upper"


@dataclass(frozen=True)
class Count:
    component_id: str  # the component to count
    expected: int      # how many must be found
    location: str = ""  # where they sit, for the operator, e.g. "Back plate, corners"


@dataclass(frozen=True)
class Product:
    id: str
    name: str
    description: str
    reference_image: str | None
    reference_resolution: tuple[int, int]
    view_box: tuple[int, int, int, int] | None
    match_on: str
    components: dict[str, Component]
    zones: dict[str, Zone]
    source_file: str
    mode: str = "zones"                                # "zones" or "count", see MODES
    counts: dict[str, Count] = field(default_factory=dict)  # component id -> Count, count mode only
    accept_confidence: float | None = None  # per-product accept threshold; None = the global default

    @property
    def min_accept(self) -> float:
        """Confidence a detection needs to count as the part: this product's own, else the global one."""
        return settings.MIN_ACCEPT_CONFIDENCE if self.accept_confidence is None else self.accept_confidence

    @property
    def is_count(self) -> bool:
        return self.mode == "count"

    @property
    def expected_assembly(self) -> dict[str, str]:
        """zone_id -> expected component_id, the shape the inspection engine takes."""
        return {zone.id: zone.component_id for zone in self.zones.values()}

    def issues(self) -> list[dict]:
        """Problems worth showing an operator that don't stop the product being used."""
        found: list[dict] = []
        width, height = self.reference_resolution

        for zone in self.zones.values():
            if zone.x < 0 or zone.y < 0 or zone.x + zone.w > width or zone.y + zone.h > height:
                found.append(
                    {
                        "level": "warning",
                        "zone": zone.id,
                        "message": f"Zone {zone.id}'s box runs outside the {width} × {height} "
                        "reference frame, so its crop will be clipped.",
                    }
                )

        used = {zone.component_id for zone in self.zones.values()} | set(self.counts)
        for component in self.components.values():
            if component.id not in used:
                found.append(
                    {
                        "level": "warning",
                        "component": component.id,
                        "message": f"{component.id} ({component.name}) is not "
                        + ("counted" if self.is_count else "expected in any zone")
                        + ", so it is never inspected.",
                    }
                )

        if self.view_box is not None:
            vx, vy, vw, vh = self.view_box
            if vx < 0 or vy < 0 or vx + vw > width or vy + vh > height:
                found.append(
                    {"level": "warning", "message": "view_box runs outside the reference frame."}
                )

        if self.reference_image and not (settings.IMAGES_DIR / self.reference_image).is_file():
            found.append(
                {
                    "level": "warning",
                    "message": f"Reference image {self.reference_image} is not in data/images.",
                }
            )
        return found


@dataclass(frozen=True)
class Catalog:
    products: dict[str, Product]  # in file-name order; the first is the default
    errors: list[str]             # one message per file that could not be loaded


# --- parsing --------------------------------------------------------------

def _text(data: dict, key: str, where: str, required: bool = True) -> str:
    value = data.get(key)
    if value is None and not required:
        return ""
    if not isinstance(value, str) or not value.strip():
        raise ProductError(f"{where} needs a non-empty text {key!r}")
    return value.strip()


def _ints(value: object, count: int, where: str) -> tuple[int, ...]:
    if (
        not isinstance(value, list)
        or len(value) != count
        or not all(isinstance(item, int) and not isinstance(item, bool) for item in value)
    ):
        raise ProductError(f"{where} should be a list of {count} whole numbers")
    return tuple(value)


def parse_product(data: object, source_file: str = "<memory>") -> Product:
    """Build a Product from decoded JSON, or raise ProductError saying what is wrong."""
    if not isinstance(data, dict):
        raise ProductError("a product file must hold one JSON object")

    product_id = _text(data, "id", "The product")
    where = f"Product {product_id}"

    match_on = data.get("match_on", "variant")
    if match_on not in MATCH_LEVELS:
        raise ProductError(f"{where}: match_on must be one of {', '.join(MATCH_LEVELS)}")

    width, height = _ints(data.get("reference_resolution"), 2, f"{where}: reference_resolution")
    if width <= 0 or height <= 0:
        raise ProductError(f"{where}: reference_resolution must be positive")

    view_box = None
    if data.get("view_box") is not None:
        view_box = _ints(data["view_box"], 4, f"{where}: view_box")
        if view_box[2] <= 0 or view_box[3] <= 0:
            raise ProductError(f"{where}: view_box width and height must be positive")

    reference_image = data.get("reference_image")
    if reference_image is not None and (not isinstance(reference_image, str) or not reference_image.strip()):
        raise ProductError(f"{where}: reference_image must be a file name")

    raw_components = data.get("components")
    if not isinstance(raw_components, list) or not raw_components:
        raise ProductError(f"{where} needs a non-empty 'components' list")
    components: dict[str, Component] = {}
    for index, raw in enumerate(raw_components, 1):
        if not isinstance(raw, dict):
            raise ProductError(f"{where}: component #{index} must be an object")
        component_id = _text(raw, "id", f"{where}: component #{index}")
        if component_id in components:
            raise ProductError(f"{where}: component id {component_id} is used twice")
        component_where = f"{where}: component {component_id}"
        components[component_id] = Component(
            id=component_id,
            name=_text(raw, "name", component_where),
            category=_text(raw, "category", component_where),
            variant=_text(raw, "variant", component_where),
        )

    mode = data.get("mode", "zones")
    if mode not in MODES:
        raise ProductError(f"{where}: mode must be one of {', '.join(MODES)}")

    counts: dict[str, Count] = {}
    if mode == "count":
        raw_counts = data.get("counts")
        if not isinstance(raw_counts, list) or not raw_counts:
            raise ProductError(f"{where} is a count product, so it needs a non-empty 'counts' list")
        for index, raw in enumerate(raw_counts, 1):
            if not isinstance(raw, dict):
                raise ProductError(f"{where}: count #{index} must be an object")
            component_id = _text(raw, "component", f"{where}: count #{index}")
            if component_id not in components:
                raise ProductError(f"{where}: count #{index} counts {component_id}, which is not in 'components'")
            if component_id in counts:
                raise ProductError(f"{where}: {component_id} is counted twice")
            expected = raw.get("expected")
            if not isinstance(expected, int) or isinstance(expected, bool) or expected < 1:
                raise ProductError(f"{where}: count for {component_id} needs 'expected', a whole number of 1 or more")
            location = _text(raw, "location", f"{where}: count for {component_id}", required=False)
            counts[component_id] = Count(component_id, expected, location)
    elif data.get("counts") is not None:
        raise ProductError(f"{where}: 'counts' is only used when mode is \"count\"")

    raw_zones = data.get("zones")
    if mode == "count":
        raw_zones = [] if raw_zones is None else raw_zones
        if not isinstance(raw_zones, list):
            raise ProductError(f"{where}: 'zones' must be a list")
    elif not isinstance(raw_zones, list) or not raw_zones:
        raise ProductError(f"{where} needs a non-empty 'zones' list")
    zones: dict[str, Zone] = {}
    for index, raw in enumerate(raw_zones, 1):
        if not isinstance(raw, dict):
            raise ProductError(f"{where}: zone #{index} must be an object")
        zone_id = _text(raw, "id", f"{where}: zone #{index}")
        if zone_id in zones:
            raise ProductError(f"{where}: zone id {zone_id} is used twice")
        zone_where = f"{where}: zone {zone_id}"
        component_id = _text(raw, "component", zone_where)
        if component_id not in components:
            raise ProductError(f"{zone_where} expects component {component_id}, which is not in 'components'")
        x, y, w, h = _ints(raw.get("box"), 4, f"{zone_where}: box")
        if w <= 0 or h <= 0:
            raise ProductError(f"{zone_where}: box width and height must be positive")
        zones[zone_id] = Zone(zone_id, x, y, w, h, component_id, _text(raw, "location", zone_where, required=False))

    accept = data.get("accept_confidence")
    if accept is not None and (isinstance(accept, bool) or not isinstance(accept, (int, float)) or not 0 < accept < 1):
        raise ProductError(f"{where}: accept_confidence must be a number between 0 and 1")

    return Product(
        id=product_id,
        name=_text(data, "name", where),
        description=_text(data, "description", where, required=False),
        reference_image=reference_image.strip() if reference_image else None,
        reference_resolution=(width, height),
        view_box=view_box,
        match_on=match_on,
        components=components,
        zones=zones,
        source_file=source_file,
        mode=mode,
        counts=counts,
        accept_confidence=None if accept is None else float(accept),
    )


# --- loading --------------------------------------------------------------

# path -> ((mtime_ns, size), Product or the error message)
_cache: dict[Path, tuple[tuple[int, int], Product | str]] = {}


def _load_file(path: Path) -> Product | str:
    stat = path.stat()
    stamp = (stat.st_mtime_ns, stat.st_size)
    cached = _cache.get(path)
    if cached is not None and cached[0] == stamp:
        return cached[1]
    try:
        loaded: Product | str = parse_product(json.loads(path.read_text(encoding="utf-8")), path.name)
    except json.JSONDecodeError as exc:
        loaded = f"{path.name}: not valid JSON ({exc.msg}, line {exc.lineno})"
    except (OSError, ProductError) as exc:
        loaded = f"{path.name}: {exc}"
    _cache[path] = (stamp, loaded)
    return loaded


def load_catalog() -> Catalog:
    products: dict[str, Product] = {}
    errors: list[str] = []
    for path in sorted(PRODUCTS_DIR.glob("*.json")):
        loaded = _load_file(path)
        if isinstance(loaded, str):
            errors.append(loaded)
        elif loaded.id in products:
            errors.append(f"{path.name}: product id {loaded.id} is already used by {products[loaded.id].source_file}")
        else:
            products[loaded.id] = loaded
    return Catalog(products, errors)


def get_product(product_id: str | None = None) -> Product:
    """The named product, or the first in the catalogue when no id is given."""
    products = load_catalog().products
    if not products:
        raise KeyError("No products are defined — add a JSON file to config/products/.")
    if product_id is None:
        return next(iter(products.values()))
    if product_id not in products:
        raise KeyError(f"Unknown product: {product_id}")
    return products[product_id]
