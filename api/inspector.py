"""
Pipeline orchestration for the web API.

Wraps the CLI chain (align -> crop zones -> detect -> engine) in a form the UI
can consume. Until the CV stack is installed, the only thing it will run is the
Simulate demo: invented detections through the real verdict logic in
inspection/engine.py, flagged so the UI says so out loud. A real photo never
gets one of those verdicts — it is refused as NotInspected, because a made-up
PASS next to a photo of a part with components missing reads as a real one.

Everything here is per product: which zones exist, which component each one
expects and how strictly it is matched all come from config/catalog.py.
"""

from __future__ import annotations

import random
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from api import capabilities
from config import settings
from config.catalog import Product, load_catalog
from inspection.engine import run_count_inspection, run_inspection
from inspection.report import format_count_report, format_report

# Detectors are expensive to construct (they load weights), so each one is built once
# and reused across requests: weights path -> ComponentDetector.
_detectors: dict[str, object] = {}

# Share of simulated inspections that come back REJECT. It is spread across
# the zones, so a product with 18 zones doesn't reject nearly every run.
SIMULATED_REJECT_RATE = 0.4

# pip names for the modules capabilities.py probes, for the NotInspected message.
PIP_NAMES = {"numpy": "numpy", "opencv": "opencv-python", "ultralytics": "ultralytics"}


class NotInspected(Exception):
    """A real photo was sent, but nothing installed here can look at it."""


def _weights_for(product: Product | None) -> str:
    """The product's own model, else the shared fine-tuned one, else the pretrained baseline."""
    trained = settings.trained_model_for(product.id if product else None)
    return str(trained if trained else settings.PRETRAINED_MODEL_PATH)


def _get_detector(product: Product | None = None):
    weights = _weights_for(product)
    if weights not in _detectors:
        from detection.detector import ComponentDetector  # heavy import, Tier 2 only

        _detectors[weights] = ComponentDetector(weights)
    return _detectors[weights]


def _fine_tuned_model_exists(product: Product | None = None) -> bool:
    return settings.trained_model_for(product.id if product else None) is not None


# --- catalogue views ------------------------------------------------------

def _reference_image(product: Product) -> dict | None:
    if not product.reference_image:
        return None
    exists = (settings.IMAGES_DIR / product.reference_image).is_file()
    return {
        "name": product.reference_image,
        "url": ("/api/sources/" + product.reference_image) if exists else None,
        "exists": exists,
    }


def summarize_product(product: Product) -> dict:
    """The short form shown in the product list."""
    return {
        "id": product.id,
        "name": product.name,
        "description": product.description,
        "file": product.source_file,
        "mode": product.mode,
        "zone_count": len(product.zones),
        "component_count": len(product.components),
        "count_total": sum(count.expected for count in product.counts.values()),
        "match_on": product.match_on,
        "reference_image": _reference_image(product),
        "issue_count": len(product.issues()),
    }


def list_products() -> dict:
    catalog = load_catalog()
    return {
        "products": [summarize_product(product) for product in catalog.products.values()],
        "default_product_id": next(iter(catalog.products), None),
        "errors": catalog.errors,
    }


def describe_product(product: Product) -> dict:
    """Everything the UI needs to render one product's zone map and checklist."""
    return {
        **summarize_product(product),
        "reference_resolution": list(product.reference_resolution),
        "view_box": None if product.view_box is None else dict(zip(("x", "y", "w", "h"), product.view_box)),
        "zones": [
            {
                "id": zone.id,
                "x": zone.x,
                "y": zone.y,
                "w": zone.w,
                "h": zone.h,
                "location": zone.location,
                "expected_component_id": zone.component_id,
            }
            for zone in product.zones.values()
        ],
        "components": [
            {"id": c.id, "name": c.name, "category": c.category, "variant": c.variant}
            for c in product.components.values()
        ],
        "counts": [
            {
                "component_id": count.component_id,
                "expected": count.expected,
                "location": count.location,
                "name": product.components[count.component_id].name,
                "category": product.components[count.component_id].category,
                "variant": product.components[count.component_id].variant,
            }
            for count in product.counts.values()
        ],
        "expected_assembly": product.expected_assembly,
        "issues": product.issues(),
        "settings": {
            "confidence_threshold": settings.CONFIDENCE_THRESHOLD,
            "min_accept_confidence": product.min_accept,
            "capture_resolution": list(settings.CAPTURE_RESOLUTION),
            "default_camera_index": settings.DEFAULT_CAMERA_INDEX,
            "pretrained_model": str(settings.PRETRAINED_MODEL_PATH),
            "fine_tuned_model": str(settings.trained_model_for(product.id) or settings.product_model_path(product.id)),
            "fine_tuned_model_exists": _fine_tuned_model_exists(product),
        },
    }


# --- detection sources ----------------------------------------------------

def _simulate_detections(product: Product, match_on: str) -> dict[str, tuple[str | None, float | None]]:
    """
    Invent plausible per-zone detections so the real verdict logic can run
    with no camera, no images and no model installed.

    Each detection names what a detector at `match_on` level would output —
    the exact variant, or only the category — and the zones that misbehave
    exercise every branch of the engine: missing, wrong part, low confidence.
    """

    def label(component) -> str:
        return component.variant if match_on == "variant" else component.category

    zone_fail = 1 - (1 - SIMULATED_REJECT_RATE) ** (1 / max(1, len(product.zones)))
    all_labels = sorted({label(c) for c in product.components.values()})

    detections: dict[str, tuple[str | None, float | None]] = {}
    for zone in product.zones.values():
        expected = product.components[zone.component_id]
        right = label(expected)
        if random.random() >= zone_fail:
            detections[zone.id] = (right, round(random.uniform(0.72, 0.98), 4))
            continue

        mode = random.choice(("missing", "wrong", "low"))
        if mode == "missing":
            detections[zone.id] = (None, None)
        elif mode == "wrong":
            # Prefer a look-alike (§14): another variant of the same kind, such
            # as the long spring where the short one belongs.
            lookalikes = sorted(
                {
                    c.variant
                    for c in product.components.values()
                    if c.category == expected.category and c.variant != expected.variant
                }
            )
            candidates = lookalikes if match_on == "variant" and lookalikes else [l for l in all_labels if l != right]
            if candidates:
                detections[zone.id] = (random.choice(candidates), round(random.uniform(0.55, 0.9), 4))
            else:
                detections[zone.id] = (None, None)
        else:
            low = product.min_accept
            detections[zone.id] = (right, round(random.uniform(max(0.05, low - 0.25), low - 0.01), 4))

    return detections


def _detect_from_image(product: Product, image, confidence: float) -> tuple[dict, list[str]]:
    """Real path: align, crop each of the product's zones, run YOLO on the crop."""
    from pipeline.align import align_part
    from pipeline.roi import crop_all_zones

    notes: list[str] = []
    aligned = align_part(image)
    height, width = aligned.shape[:2]
    ref_width, ref_height = product.reference_resolution
    if (width, height) != (ref_width, ref_height):
        notes.append(
            f"This frame is {width} × {height}, but {product.name}'s zones were measured on a "
            f"{ref_width} × {ref_height} image — the boxes won't line up until Step 4 alignment exists."
        )
    crops = crop_all_zones(aligned, product.zones)
    detector = _get_detector(product)

    detections: dict[str, tuple[str | None, float | None]] = {}
    for zone_id, crop in crops.items():
        if getattr(crop, "size", 0) == 0:
            notes.append(f"Zone {zone_id} crop is empty — its box is outside the image. Check config/products/.")
            detections[zone_id] = (None, None)
            continue
        best = detector.best_detection(crop, confidence_threshold=confidence)
        detections[zone_id] = (None, None) if best is None else (best.class_name, best.confidence)

    if not _fine_tuned_model_exists(product):
        notes.append(
            f"No fine-tuned model yet — running the pretrained {Path(detector.weights_path).name}, "
            "so expect MISSING for any part it wasn't trained on."
        )
    return detections, notes


def _simulate_count_detections(product: Product, match_on: str) -> list[dict]:
    """
    Invent a whole-frame detection list for a count product: usually the right number of each
    part, sometimes one short, one doubtful or one too many, so every count status shows up.
    Boxes are scattered over the reference frame so the console has something to draw.
    """
    width, height = product.reference_resolution
    detections: list[dict] = []
    fail = 1 - (1 - SIMULATED_REJECT_RATE) ** (1 / max(1, len(product.counts)))
    for count in product.counts.values():
        component = product.components[count.component_id]
        label = component.variant if match_on == "variant" else component.category
        confidences = [round(random.uniform(0.72, 0.98), 4) for _ in range(count.expected)]
        if random.random() < fail:
            mode = random.choice(("missing", "low", "extra"))
            if mode == "missing":
                confidences.pop()
            elif mode == "low":
                low = product.min_accept
                confidences[-1] = round(random.uniform(max(0.05, low - 0.25), low - 0.01), 4)
            else:
                confidences.append(round(random.uniform(0.55, 0.9), 4))
        size = max(8, min(width, height) // 12)
        for confidence in confidences:
            detections.append(
                {
                    "class_name": label,
                    "confidence": confidence,
                    "box": {
                        "x": random.randint(0, max(0, width - size)),
                        "y": random.randint(0, max(0, height - size)),
                        "w": size,
                        "h": size,
                    },
                }
            )
    return detections


def _detect_whole_frame(product: Product, image, confidence: float) -> list[dict]:
    """Real count path: every detection in the frame, with its box in the photo's pixels."""
    detector = _get_detector(product)
    return [
        {
            "class_name": d.class_name,
            "confidence": round(d.confidence, 4),
            "box": dict(zip(("x", "y", "w", "h"), d.box)),
        }
        for d in detector.detect(image, confidence_threshold=confidence)
    ]


def _count_record(product: Product, detections: list[dict], match_on: str) -> tuple[dict, str, bool]:
    """The count-specific part of a record: per-class counts, the detections and the report."""
    result = run_count_inspection(
        [(d["class_name"], d["confidence"]) for d in detections],
        {component_id: count.expected for component_id, count in product.counts.items()},
        product.components,
        product.min_accept,
        match_on,
    )
    counts = []
    for row in result.count_results:
        first = product.components[row.component_ids[0]]
        counts.append(
            {
                "label": row.label,
                "component_ids": row.component_ids,
                "name": first.name if len(row.component_ids) == 1 else row.label,
                "location": "; ".join(
                    product.counts[c].location for c in row.component_ids if product.counts[c].location
                ),
                "expected": row.expected,
                "found": row.found,
                "doubtful": row.doubtful,
                "status": row.status.value,
            }
        )
    fields = {"counts": counts, "detections": detections, "unexpected": result.unexpected}
    return fields, format_count_report(result, product), result.overall_pass


# --- public entry point ---------------------------------------------------

def inspect(
    image=None,
    *,
    product: Product,
    source: dict,
    confidence: float | None = None,
    force_simulate: bool = False,
) -> dict:
    """
    Run one inspection of `product` and return a JSON-serializable record.

    `image` is a decoded BGR array (Tier 1+) or None. A `source` of kind
    "simulated" (or `force_simulate`) runs the demo: invented detections, real
    PASS/FAIL logic. Any other source is a real photo, and raises NotInspected
    unless a detector that has learned this product's parts can run on it.
    """
    caps = capabilities.detect()
    threshold = settings.CONFIDENCE_THRESHOLD if confidence is None else confidence
    started = time.perf_counter()

    simulated = force_simulate or source.get("kind") == "simulated"
    if not simulated and (image is None or not caps.can_detect):
        missing = ", ".join(PIP_NAMES.get(name, name) for name in caps.missing())
        reason = f"this PC can't run detection yet (missing: {missing})" if missing else "the image could not be read"
        raise NotInspected(
            f"{source.get('name') or 'This photo'} was NOT inspected: {reason}. "
            "No PASS or REJECT was given, because it would have been made up. Use Simulate for a demo."
        )
    match_on = product.match_on
    notes: list[str] = []
    if simulated:
        notes.append("Detections are SIMULATED — install numpy, opencv-python and ultralytics for real inference.")
        weights = None
    else:
        detector = _get_detector(product)
        known = detector.class_names
        variants = {c.variant for c in product.components.values()}
        categories = {c.category for c in product.components.values()}
        if match_on == "variant" and not known & variants:
            # A detector that wasn't trained on this product only knows generic classes,
            # so asking it for exact variants would fail every zone. Fall back, and say what it costs.
            match_on = "category"
            notes.append(
                "The model doesn't know the exact parts, so they are checked by type only — a wrong variant of "
                "the right type (the long spring in the short spring's place, say) would pass."
            )
        wanted = variants if match_on == "variant" else categories
        if not known & wanted:
            # Every zone would come back MISSING whatever the photo shows, so a REJECT would mean nothing.
            raise NotInspected(
                f"{source.get('name') or 'This photo'} was NOT inspected: the model "
                f"{Path(detector.weights_path).name} has never learned any of {product.name}'s parts, so it "
                "would reject every photo, good or not. Train it on this product's photos first (plan Steps 6-8)."
            )
        unknown = sorted(wanted - known)
        if unknown:
            where = "those parts" if product.is_count else "those zones"
            notes.append(f"The model has not learned {', '.join(unknown)} — {where} will come back MISSING.")
        weights = detector.weights_path

    if product.is_count:
        if simulated:
            found = _simulate_count_detections(product, match_on)
        else:
            found = _detect_whole_frame(product, image, threshold)
            if not _fine_tuned_model_exists(product):
                notes.append(
                    f"No model trained on {product.name} yet — running {Path(str(weights)).name}, "
                    "so expect parts it wasn't trained on to come back MISSING."
                )
        fields, report_text, overall_pass = _count_record(product, found, match_on)
        if fields["unexpected"]:
            seen = ", ".join(f"{n} × {label}" for label, n in fields["unexpected"].items())
            notes.append(f"Also seen, not counted for this product: {seen}.")
        return {
            "id": uuid.uuid4().hex[:12],
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "product_id": product.id,
            "product_name": product.name,
            "mode": "count",
            "overall": "PASS" if overall_pass else "REJECT",
            "zones": [],
            **fields,
            "source": source,
            "simulated": simulated,
            "match_on": match_on,
            "confidence_threshold": threshold,
            "min_accept_confidence": product.min_accept,
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            "weights": weights,
            "tier": caps.tier,
            "notes": notes,
            "report_text": report_text,
        }

    if simulated:
        detections = _simulate_detections(product, match_on)
    else:
        detections, detect_notes = _detect_from_image(product, image, threshold)
        notes.extend(detect_notes)

    result = run_inspection(
        detections, product.expected_assembly, product.components, product.min_accept, match_on
    )
    duration_ms = round((time.perf_counter() - started) * 1000, 1)

    zones = []
    for zone_result in result.zone_results:
        zone = product.zones[zone_result.zone_id]
        expected = product.components[zone_result.expected_component_id]
        zones.append(
            {
                "zone_id": zone.id,
                "location": zone.location,
                "expected_component_id": expected.id,
                "expected_component_name": expected.name,
                "expected_category": expected.category,
                "expected_variant": expected.variant,
                "detected_class": zone_result.detected_class,
                "confidence": zone_result.confidence,
                "status": zone_result.status.value,
                "box": {"x": zone.x, "y": zone.y, "w": zone.w, "h": zone.h},
            }
        )

    return {
        "id": uuid.uuid4().hex[:12],
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "product_id": product.id,
        "product_name": product.name,
        "mode": "zones",
        "overall": "PASS" if result.overall_pass else "REJECT",
        "zones": zones,
        "source": source,
        "simulated": simulated,
        "match_on": match_on,
        "confidence_threshold": threshold,
        "min_accept_confidence": product.min_accept,
        "duration_ms": duration_ms,
        "weights": weights,
        "tier": caps.tier,
        "notes": notes,
        "report_text": format_report(result, product),
    }
