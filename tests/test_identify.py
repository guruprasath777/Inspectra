"""
Tests for api/identify.py — the Identify tab names what a model finds, and refuses honestly
when nothing can look at the frame. A stand-in detector replaces YOLO.

Run with:
    python tests/test_identify.py
"""

import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api import capabilities, identify  # noqa: E402
from api.capabilities import Capabilities  # noqa: E402
from config import settings  # noqa: E402

TIER_0 = Capabilities(numpy=False, opencv=False, ultralytics=False)
TIER_2 = Capabilities(numpy=True, opencv=True, ultralytics=True)


class _Frame:
    shape = (480, 640, 3)


class _Detector:
    class_names = {"hex_nut", "flat_washer", "wood_screw"}

    def detect(self, image, confidence_threshold=None):
        return [
            SimpleNamespace(class_name="hex_nut", confidence=0.61, box=(10, 20, 30, 30)),
            SimpleNamespace(class_name="wood_screw", confidence=0.88, box=(100, 50, 20, 60)),
            SimpleNamespace(class_name="hex_nut", confidence=0.93, box=(200, 80, 30, 30)),
        ]


def _with(caps, action):
    original_caps, original_detector = capabilities.detect, identify._detector
    capabilities.detect = lambda: caps
    identify._detector = lambda name: _Detector()
    try:
        return action()
    finally:
        capabilities.detect, identify._detector = original_caps, original_detector


def test_names_and_counts_what_the_model_finds():
    result = _with(TIER_2, lambda: identify.identify(_Frame(), "fasteners.pt", 0.25))
    assert result["counts"] == {"hex_nut": 2, "wood_screw": 1}
    assert [d["confidence"] for d in result["detections"]] == [0.93, 0.88, 0.61]
    assert result["detections"][0]["box"] == {"x": 200, "y": 80, "w": 30, "h": 30}
    assert result["image_size"] == [640, 480]
    assert result["classes"] == ["flat_washer", "hex_nut", "wood_screw"]


def test_refuses_without_the_cv_stack():
    try:
        _with(TIER_0, lambda: identify.identify(_Frame(), "fasteners.pt"))
    except identify.IdentifyError as exc:
        assert "ultralytics" in str(exc)
        return
    raise AssertionError("identified parts with nothing able to look at the frame")


def test_lists_trained_models_but_not_open_vocabulary_ones():
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        for name in ("p02.pt", "fasteners.pt", "yolov8s-worldv2.pt", "notes.txt"):
            (folder / name).write_bytes(b"x")
        original = settings.MODELS_DIR
        settings.MODELS_DIR = folder
        try:
            models = {m["name"]: m["description"] for m in identify.list_models()}
        finally:
            settings.MODELS_DIR = original
    assert set(models) == {"fasteners.pt", "p02.pt"}
    assert models["p02.pt"] == "Product P02 model"


def test_unknown_model_is_refused():
    try:
        identify._detector("..\\secrets.pt")
    except identify.IdentifyError as exc:
        assert "No model" in str(exc)
        return
    raise AssertionError("a path outside models/ was accepted")
