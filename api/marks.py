"""
Part marks for training — Step 7 of the plan (docs/PLAN.md §12).

On the Mark page the operator marks every zone of a product on one photo: where the part sits
(its box, in that photo's pixels) and whether it is there. One JSON file per photo, at
data/annotations/<product id>/<photo name>.json:

    {
      "image": "good_0001.jpg",
      "product_id": "P01",
      "image_size": [1920, 1080],
      "zones": [
        { "zone": "J01", "box": [1045, 518, 60, 60], "state": "present" },
        { "zone": "J05", "box": [1165, 245, 140, 480], "state": "missing" },
        { "zone": "J11", "box": [280, 730, 130, 90], "state": "wrong", "actual": "knob_lobed" }
      ],
      "updated": "2026-09-14T10:30:00+00:00"
    }

  present  the expected part is there
  missing  nothing is there; the box still records where it belongs, for scoring
  wrong    a different part is there (§14), and "actual" names its variant

The files keep what YOLO labels can't — which zone a box belongs to, and where a missing part
should have been — so detector labels are generated from them (yolo_lines) instead of being
edited by hand. Stdlib only: marking needs no CV stack.

The page can also turn one photo's boxes into the product's zone map (set_zone_map). That is how
the zones get re-measured once the fixed camera is in place.

A count product (config/catalog.py, "mode": "count") has no zones, so its photos are marked with
free boxes instead: one box round every part that is visible, named by its detector class. A
missing part simply has no box. An empty list is a valid mark — a photo with no parts showing.

    {
      "image": "p02_0001.jpg",
      "product_id": "P02",
      "mode": "count",
      "image_size": [4000, 3000],
      "boxes": [
        { "box": [412, 230, 64, 64], "label": "screw" },
        { "box": [3410, 245, 66, 63], "label": "screw" }
      ],
      "updated": "2026-11-23T10:30:00+00:00"
    }
"""

from __future__ import annotations

import json
import struct
import threading
from datetime import datetime, timezone
from pathlib import Path

import config.catalog as catalog
from config import settings
from config.catalog import Product, parse_product

MARKS_DIR: Path = settings.ANNOTATIONS_DIR
STATES = ("present", "missing", "wrong")

_lock = threading.Lock()


class MarkError(ValueError):
    """Marks that can't be saved, with a message the operator can act on."""


# --- photo size -----------------------------------------------------------

# JPEG start-of-frame markers. C4, C8 and CC sit in the same range but are not frames.
_JPEG_FRAMES = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


def image_size(path: Path) -> tuple[int, int] | None:
    """(width, height) from a PNG or JPEG header, or None for any other file."""
    try:
        with path.open("rb") as fh:
            head = fh.read(24)
            if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
                width, height = struct.unpack(">II", head[16:24])
                return width, height
            if head[:2] != b"\xff\xd8":
                return None
            fh.seek(2)
            while True:
                if fh.read(1) != b"\xff":
                    return None
                code = fh.read(1)
                while code == b"\xff":  # fill bytes before the marker code
                    code = fh.read(1)
                if not code or code[0] in (0xD9, 0xDA):  # end of image / start of scan, no frame seen
                    return None
                if code[0] == 0x01 or 0xD0 <= code[0] <= 0xD7:  # standalone markers carry no length
                    continue
                raw_length = fh.read(2)
                if len(raw_length) < 2:
                    return None
                if code[0] in _JPEG_FRAMES:
                    frame = fh.read(5)
                    if len(frame) < 5:
                        return None
                    height, width = struct.unpack(">HH", frame[1:5])
                    return width, height
                fh.seek(struct.unpack(">H", raw_length)[0] - 2, 1)
    except OSError:
        return None


# --- JSON layout ----------------------------------------------------------

def _inline(item: object) -> str:
    text = json.dumps(item, ensure_ascii=False)
    return "{ " + text[1:-1] + " }" if isinstance(item, dict) else text


def _dump(data: dict, one_per_line: tuple[str, ...]) -> str:
    """
    Top-level keys one per line, and each item of the named lists on its own line — the layout
    of the hand-written product files, so rewriting one doesn't reformat it.
    """
    keys = list(data)
    lines = []
    for index, key in enumerate(keys):
        value = data[key]
        comma = "," if index < len(keys) - 1 else ""
        if key in one_per_line and isinstance(value, list) and value:
            body = ",\n".join("    " + _inline(item) for item in value)
            lines.append(f"  {json.dumps(key)}: [\n{body}\n  ]{comma}")
        else:
            lines.append(f"  {json.dumps(key)}: {json.dumps(value, ensure_ascii=False)}{comma}")
    return "{\n" + "\n".join(lines) + "\n}\n"


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8", newline="\n")
    temporary.replace(path)


# --- marks ----------------------------------------------------------------

def _mark_path(product_id: str, image_name: str) -> Path:
    return MARKS_DIR / product_id / f"{image_name}.json"


def _whole_numbers(value: object, count: int) -> bool:
    return (
        isinstance(value, list)
        and len(value) == count
        and all(isinstance(item, int) and not isinstance(item, bool) for item in value)
    )


def _checked_size(image_name: str, data: object, size: tuple[int, int] | None) -> tuple[int, int]:
    if not isinstance(data, dict):
        raise MarkError("Marks must be a JSON object.")
    claimed = data.get("image_size")
    if not _whole_numbers(claimed, 2) or min(claimed) <= 0:
        raise MarkError("image_size should be [width, height] in pixels.")
    width, height = claimed
    if size is not None and (width, height) != size:
        raise MarkError(
            f"{image_name} is {size[0]} × {size[1]} pixels, but these marks were drawn on a "
            f"{width} × {height} image. Reload the photo and mark it again."
        )
    return width, height


def _validate_count(product: Product, image_name: str, data: dict, width: int, height: int) -> dict:
    """Free boxes for a count product: each inside the photo and named by one of its classes."""
    raw_boxes = data.get("boxes")
    if not isinstance(raw_boxes, list):
        raise MarkError("boxes should be a list (it may be empty).")
    classes = class_names(product)
    boxes = []
    for index, raw in enumerate(raw_boxes, 1):
        if not isinstance(raw, dict):
            raise MarkError(f"Box #{index} should be an object.")
        box = raw.get("box")
        if not _whole_numbers(box, 4):
            raise MarkError(f"Box #{index}: box should be 4 whole numbers, [x, y, w, h].")
        x, y, w, h = box
        if w <= 0 or h <= 0:
            raise MarkError(f"Box #{index}: width and height must be positive.")
        if x < 0 or y < 0 or x + w > width or y + h > height:
            raise MarkError(f"Box #{index} runs outside the {width} × {height} photo.")
        label = raw.get("label")
        if label not in classes:
            raise MarkError(f"Box #{index}: label must be one of {', '.join(classes)}.")
        boxes.append({"box": [x, y, w, h], "label": label})
    return {
        "image": image_name,
        "product_id": product.id,
        "mode": "count",
        "image_size": [width, height],
        "boxes": boxes,
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def expected_per_class(product: Product) -> dict[str, int]:
    """Detector class -> how many a complete count product shows."""
    totals: dict[str, int] = {}
    for count in product.counts.values():
        label = product.components[count.component_id].variant
        totals[label] = totals.get(label, 0) + count.expected
    return totals


def validate(product: Product, image_name: str, data: object, size: tuple[int, int] | None) -> dict:
    """
    The record to store for these marks, or MarkError saying what is wrong.

    `size` is the photo's real size when its header could be read; the marks must have been drawn
    on an image of exactly that size, or every box would be off.
    """
    width, height = _checked_size(image_name, data, size)
    if product.is_count:
        return _validate_count(product, image_name, data, width, height)

    raw_zones = data.get("zones")
    if not isinstance(raw_zones, list):
        raise MarkError("zones should be a list.")
    variants = {component.variant for component in product.components.values()}
    marked: dict[str, dict] = {}
    for index, raw in enumerate(raw_zones, 1):
        if not isinstance(raw, dict):
            raise MarkError(f"Mark #{index} should be an object.")
        zone_id = raw.get("zone")
        if zone_id not in product.zones:
            raise MarkError(f"{zone_id!r} is not one of {product.id}'s zones.")
        if zone_id in marked:
            raise MarkError(f"Zone {zone_id} is marked twice.")

        box = raw.get("box")
        if not _whole_numbers(box, 4):
            raise MarkError(f"Zone {zone_id}: box should be 4 whole numbers, [x, y, w, h].")
        x, y, w, h = box
        if w <= 0 or h <= 0:
            raise MarkError(f"Zone {zone_id}: box width and height must be positive.")
        if x < 0 or y < 0 or x + w > width or y + h > height:
            raise MarkError(f"Zone {zone_id}: box runs outside the {width} × {height} photo.")

        state = raw.get("state")
        if state not in STATES:
            raise MarkError(f"Zone {zone_id}: state must be one of {', '.join(STATES)}.")
        entry = {"zone": zone_id, "box": [x, y, w, h], "state": state}
        if state == "wrong":
            expected = product.components[product.zones[zone_id].component_id].variant
            actual = raw.get("actual")
            if actual not in variants or actual == expected:
                raise MarkError(f"Zone {zone_id}: pick which part is there instead of {expected}.")
            entry["actual"] = actual
        marked[zone_id] = entry

    unmarked = [zone_id for zone_id in product.zones if zone_id not in marked]
    if unmarked:
        raise MarkError(f"Every zone needs a mark. Still unmarked: {', '.join(unmarked)}.")

    return {
        "image": image_name,
        "product_id": product.id,
        "image_size": [width, height],
        "zones": [marked[zone_id] for zone_id in product.zones],
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def load(product: Product, image_name: str) -> dict | None:
    """The saved marks for one photo, or None when it hasn't been marked for this product."""
    path = _mark_path(product.id, image_name)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MarkError(f"data/annotations/{product.id}/{path.name} can't be read ({exc}). Fix or delete it.") from exc
    if not isinstance(data, dict):
        raise MarkError(f"data/annotations/{product.id}/{path.name} doesn't hold marks. Fix or delete it.")
    return data


def save(product: Product, image_name: str, data: object, size: tuple[int, int] | None) -> dict:
    record = validate(product, image_name, data, size)
    with _lock:
        _write(_mark_path(product.id, image_name), _dump(record, ("boxes",) if product.is_count else ("zones",)))
    return record


def summary(product: Product, image_name: str) -> dict:
    """How far one photo is marked, for the photo list."""
    try:
        record = load(product, image_name)
    except MarkError as exc:
        return {"marked": False, "outdated": False, "missing": 0, "wrong": 0, "updated": None, "error": str(exc)}
    if record is None:
        return {"marked": False, "outdated": False, "missing": 0, "wrong": 0, "updated": None, "error": None}
    if product.is_count:
        boxes = [mark for mark in record.get("boxes") or [] if isinstance(mark, dict)]
        seen: dict[str, int] = {}
        for mark in boxes:
            seen[mark.get("label")] = seen.get(mark.get("label"), 0) + 1
        return {
            "marked": True,
            # Marked as a zones product, before this product became a count product.
            "outdated": record.get("mode") != "count",
            "missing": sum(max(0, n - seen.get(label, 0)) for label, n in expected_per_class(product).items()),
            "wrong": 0,
            "boxes": len(boxes),
            "updated": record.get("updated"),
            "error": None,
        }
    zones = [mark for mark in record.get("zones") or [] if isinstance(mark, dict)]
    return {
        "marked": True,
        # The product's zones changed after this photo was marked.
        "outdated": {mark.get("zone") for mark in zones} != set(product.zones),
        "missing": sum(1 for mark in zones if mark.get("state") == "missing"),
        "wrong": sum(1 for mark in zones if mark.get("state") == "wrong"),
        "updated": record.get("updated"),
        "error": None,
    }


# --- detector labels ------------------------------------------------------

def class_names(product: Product) -> list[str]:
    """Detector classes: each variant once, in the order the product lists its components."""
    return list(dict.fromkeys(component.variant for component in product.components.values()))


def yolo_lines(product: Product, record: dict) -> list[str]:
    """YOLO label lines for one marked photo, `class cx cy w h` normalised. Missing parts get none."""
    classes = class_names(product)
    width, height = record["image_size"]
    lines = []
    if product.is_count:
        for mark in record["boxes"]:
            x, y, w, h = mark["box"]
            lines.append(
                f"{classes.index(mark['label'])} {(x + w / 2) / width:.6f} {(y + h / 2) / height:.6f} "
                f"{w / width:.6f} {h / height:.6f}"
            )
        return lines
    for mark in record["zones"]:
        if mark["state"] == "missing":
            continue
        zone = product.zones[mark["zone"]]
        variant = mark["actual"] if mark["state"] == "wrong" else product.components[zone.component_id].variant
        x, y, w, h = mark["box"]
        lines.append(
            f"{classes.index(variant)} {(x + w / 2) / width:.6f} {(y + h / 2) / height:.6f} "
            f"{w / width:.6f} {h / height:.6f}"
        )
    return lines


# --- zone map -------------------------------------------------------------

def _view_box(boxes: list[list[int]], width: int, height: int) -> list[int]:
    """Every zone plus a margin, clamped to the photo."""
    left = min(box[0] for box in boxes)
    top = min(box[1] for box in boxes)
    right = max(box[0] + box[2] for box in boxes)
    bottom = max(box[1] + box[3] for box in boxes)
    pad = round(max(right - left, bottom - top) * 0.08)
    x, y = max(0, left - pad), max(0, top - pad)
    return [x, y, min(width, right + pad) - x, min(height, bottom + pad) - y]


def set_zone_map(product: Product, image_name: str, data: object, size: tuple[int, int] | None) -> Product:
    """
    Make one photo's boxes the product's zone map: its reference image and resolution, every
    zone's box and a view_box around them. Components and everything else in the file are left
    alone, and the previous file is kept in config/products/previous/.
    """
    if product.is_count:
        raise MarkError(f"{product.name} is checked by count, so it has no zone map to set.")
    record = validate(product, image_name, data, size)
    width, height = record["image_size"]
    boxes = {mark["zone"]: mark["box"] for mark in record["zones"]}
    path = catalog.PRODUCTS_DIR / product.source_file

    with _lock:
        original = path.read_text(encoding="utf-8")
        raw = json.loads(original)
        if raw.get("id") != product.id or {zone.get("id") for zone in raw.get("zones", [])} != set(boxes):
            raise MarkError(f"{product.source_file} changed on disk. Reload the page and try again.")
        raw["reference_image"] = image_name
        raw["reference_resolution"] = [width, height]
        raw["view_box"] = _view_box(list(boxes.values()), width, height)
        for zone in raw["zones"]:
            zone["box"] = boxes[zone["id"]]
        parse_product(raw, product.source_file)  # never write a file the catalogue would reject

        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        _write(catalog.PRODUCTS_DIR / "previous" / f"{path.stem}.{stamp}.json", original)
        _write(path, _dump(raw, ("components", "zones")))

    return catalog.get_product(product.id)


SUGGEST_CONFIDENCE = 0.25
_suggest_detectors: dict[str, object] = {}


def suggest(product: Product, path: Path) -> dict:
    """
    Boxes the product's own model (models/<product>.pt) finds on a photo, to start marking from.
    Nothing is saved: the Mark page shows them as unsaved boxes for the user to fix. Only classes
    the product knows are kept. MarkError when there is no model or no CV stack.
    """
    from api import capabilities  # local: keeps this module's import light

    if not product.is_count:
        raise MarkError("Suggested boxes are only for count products.")
    model_path = settings.product_model_path(product.id)
    if not model_path.is_file():
        raise MarkError(
            f"{product.id} has no model yet ({model_path.name}). Mark some photos by hand, then train one."
        )
    if not capabilities.detect().can_detect:
        raise MarkError("Suggesting boxes needs numpy, opencv-python and ultralytics (the .venv).")
    import cv2  # Tier 1

    image = cv2.imread(str(path))
    if image is None:
        raise MarkError(f"{path.name} could not be read as an image.")
    key = f"{model_path}:{model_path.stat().st_mtime_ns}"  # a retrained model is reloaded
    if key not in _suggest_detectors:
        _suggest_detectors.clear()
        from detection.detector import ComponentDetector  # Tier 2

        _suggest_detectors[key] = ComponentDetector(model_path)
    detector = _suggest_detectors[key]
    known = set(class_names(product))
    found = detector.detect(image, confidence_threshold=SUGGEST_CONFIDENCE)
    height, width = image.shape[:2]
    return {
        "model": model_path.name,
        "image_size": [width, height],
        "boxes": [
            {"label": d.class_name, "box": list(d.box), "confidence": round(d.confidence, 3)}
            for d in sorted(found, key=lambda d: -d.confidence)
            if d.class_name in known
        ],
    }
