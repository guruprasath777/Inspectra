"""
The Identify tab: point any trained model at a frame and say what is in it.

No product, no expected counts, no verdict and nothing written to history — it only names what
the model finds ("hex_nut 87%", "screw 64%"). Used for trying out a model on loose parts.

Models are the .pt files in models/: each product's own model (p02.pt), and general ones such as
fasteners_merged.pt, trained by training/train.py --dataset fasteners_merged. Open-vocabulary models (YOLO-World) are left
out: they need a text prompt, and on this project's parts they did not work (PROGRESS, 23 Nov).
Nothing here imports the CV stack at module scope, so the API still starts at Tier 0.
"""

from __future__ import annotations

import base64
import time
from pathlib import Path

from api import capabilities
from config import settings

_detectors: dict[str, object] = {}

# What each model is for, shown in the picker. Files not listed get a plain description.
DESCRIPTIONS = {
    "fasteners_merged": "Loose fasteners: bolt, nut, screw, washer, wing nut (YOLO11s, 4,339 real photos)",
    "screws_public": "Screws and empty screw holes, from public datasets",
    "f01": "Hex nut, hex bolt and flange bolt: trained on your own photos",
}


class IdentifyError(RuntimeError):
    """Nothing can be identified: no CV stack, no such model, or the frame can't be read."""


def _is_open_vocabulary(path: Path) -> bool:
    return "world" in path.stem.lower() or path.stem.lower().startswith("yoloe")


def list_models() -> list[dict]:
    """Every usable trained model in models/, product models included."""
    models = []
    for path in sorted(settings.MODELS_DIR.glob("*.pt")) if settings.MODELS_DIR.is_dir() else []:
        if _is_open_vocabulary(path):
            continue
        stem = path.stem.lower()
        description = DESCRIPTIONS.get(stem) or (
            f"Product {path.stem.upper()} model" if stem.startswith("p") and stem[1:].isdigit() else "Trained model"
        )
        models.append({"name": path.name, "description": description, "size_mb": round(path.stat().st_size / 1e6, 1)})
    return models


def _detector(name: str):
    path = settings.MODELS_DIR / name
    if Path(name).name != name or path.suffix != ".pt" or not path.is_file() or _is_open_vocabulary(path):
        raise IdentifyError(f"No model called {name!r} in models/.")
    key = str(path)
    if key not in _detectors:
        from detection.detector import ComponentDetector  # heavy import, Tier 2 only

        _detectors[key] = ComponentDetector(path)
    return _detectors[key]


def classes_of(name: str) -> list[str]:
    caps = capabilities.detect()
    if not caps.can_detect:
        raise IdentifyError("Identifying parts needs numpy, opencv-python and ultralytics.")
    return sorted(_detector(name).class_names)


def identify(image, model: str, confidence: float | None = None, with_frame: bool = False) -> dict:
    """What `model` finds in `image` (a BGR array): every box with its class and confidence."""
    caps = capabilities.detect()
    if not caps.can_detect:
        raise IdentifyError("Identifying parts needs numpy, opencv-python and ultralytics.")
    if image is None:
        raise IdentifyError("The frame could not be read.")
    threshold = settings.CONFIDENCE_THRESHOLD if confidence is None else confidence
    detector = _detector(model)
    started = time.perf_counter()
    found = detector.detect(image, confidence_threshold=threshold)
    detections = sorted(
        (
            {"class_name": d.class_name, "confidence": round(d.confidence, 4), "box": dict(zip(("x", "y", "w", "h"), d.box))}
            for d in found
        ),
        key=lambda d: -d["confidence"],
    )
    counts: dict[str, int] = {}
    for d in detections:
        counts[d["class_name"]] = counts.get(d["class_name"], 0) + 1
    height, width = image.shape[:2]
    result = {
        "model": model,
        "classes": sorted(detector.class_names),
        "confidence_threshold": threshold,
        "image_size": [width, height],
        "detections": detections,
        "counts": dict(sorted(counts.items(), key=lambda kv: -kv[1])),
        "duration_ms": round((time.perf_counter() - started) * 1000, 1),
    }
    if with_frame:
        import cv2  # Tier 1

        ok, buf = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        if ok:
            result["frame"] = "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")
    return result
