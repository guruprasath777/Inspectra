"""
YOLO detection wrapper — Steps 3, 5 and 8 of the plan.

Wraps Ultralytics YOLO so the rest of the system doesn't care whether it's
talking to the pretrained COCO model (Step 3: baseline test) or your
fine-tuned model (Step 8: after annotation + training). Swap which weights
get loaded via config/settings.py.

Note on Step 3 (test existing models first): the stock COCO model (yolov8n.pt)
does NOT include classes like "screw" or "nut" — COCO doesn't have fastener
classes. So this will run and prove the pipeline works, but real component
detection requires either:
  (a) a specialized pretrained fastener/industrial-parts model (search for
      one — e.g. on Roboflow Universe — and point PRETRAINED_MODEL_PATH at
      its weights), or
  (b) your own fine-tuned model once you've annotated data (Step 8).
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from ultralytics import YOLO

from config import settings


@dataclass(frozen=True)
class Detection:
    class_name: str
    confidence: float
    box: tuple[int, int, int, int]  # x, y, w, h in the input crop's coords


class ComponentDetector:
    """Thin wrapper around an Ultralytics YOLO model."""

    def __init__(self, weights_path: str | Path | None = None):
        # Prefer a fine-tuned model if it exists; otherwise fall back to the
        # pretrained baseline (Step 3).
        if weights_path is None:
            if Path(settings.FINE_TUNED_MODEL_PATH).exists():
                weights_path = settings.FINE_TUNED_MODEL_PATH
            else:
                weights_path = settings.PRETRAINED_MODEL_PATH
        self.weights_path = str(weights_path)
        self.model = YOLO(self.weights_path)

    @property
    def class_names(self) -> set[str]:
        """Every class the loaded weights can output."""
        names = self.model.names
        return set(names.values()) if isinstance(names, dict) else set(names)

    def detect(self, image: np.ndarray, confidence_threshold: float | None = None) -> list[Detection]:
        """Run detection on a single image/crop. Returns a list of Detection."""
        threshold = confidence_threshold if confidence_threshold is not None else settings.CONFIDENCE_THRESHOLD
        results = self.model.predict(image, conf=threshold, verbose=False)

        detections: list[Detection] = []
        for result in results:
            names = result.names
            for box in result.boxes:
                cls_id = int(box.cls[0])
                conf = float(box.conf[0])
                x1, y1, x2, y2 = box.xyxy[0].tolist()
                detections.append(
                    Detection(
                        class_name=names[cls_id],
                        confidence=conf,
                        box=(int(x1), int(y1), int(x2 - x1), int(y2 - y1)),
                    )
                )
        return detections

    def best_detection(self, image: np.ndarray, confidence_threshold: float | None = None) -> Detection | None:
        """Convenience: highest-confidence detection in a zone crop, or None."""
        dets = self.detect(image, confidence_threshold)
        if not dets:
            return None
        return max(dets, key=lambda d: d.confidence)
