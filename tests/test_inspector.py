"""
Tests for api/inspector.py — a real photo never gets a made-up verdict.

Run with:
    python tests/test_inspector.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api import capabilities, inspector  # noqa: E402
from api.capabilities import Capabilities  # noqa: E402
from config.catalog import get_product  # noqa: E402

PHOTO = {"kind": "file", "name": "ref_0005.jpg", "url": "/api/sources/ref_0005.jpg"}
DEMO = {"kind": "simulated", "name": None, "url": None}
TIER_0 = Capabilities(numpy=False, opencv=False, ultralytics=False)
TIER_1 = Capabilities(numpy=True, opencv=True, ultralytics=False)
TIER_2 = Capabilities(numpy=True, opencv=True, ultralytics=True)


class _CocoDetector:
    """Stands in for the stock yolov8n.pt, which knows none of P01's parts."""

    weights_path = "yolov8n.pt"
    class_names = {"person", "bicycle", "cup", "scissors"}


def _with_capabilities(caps, action):
    """Run `action` as if only the packages in `caps` were installed."""
    original = capabilities.detect
    capabilities.detect = lambda: caps
    try:
        return action()
    finally:
        capabilities.detect = original


def _assert_not_inspected(caps, image, expect="ultralytics"):
    try:
        _with_capabilities(caps, lambda: inspector.inspect(image, product=get_product("P01"), source=PHOTO))
    except inspector.NotInspected as exc:
        assert "ref_0005.jpg" in str(exc), exc
        assert expect in str(exc), exc
        return
    raise AssertionError("a photo nothing looked at was given a verdict")


def test_photo_is_not_inspected_without_image_libraries():
    _assert_not_inspected(TIER_0, image=None)


def test_photo_is_not_inspected_without_a_detector():
    # Tier 1 can open the photo, but there is still nothing to find the parts with.
    _assert_not_inspected(TIER_1, image=object())


def test_photo_is_not_inspected_by_a_model_that_knows_none_of_the_parts():
    # Tier 2 with the stock model: it would report every zone MISSING, good part or not.
    original = inspector._get_detector
    inspector._get_detector = lambda product=None: _CocoDetector()
    try:
        _assert_not_inspected(TIER_2, image=object(), expect="yolov8n.pt")
    finally:
        inspector._get_detector = original


def test_simulate_demo_still_runs_and_is_flagged():
    record = _with_capabilities(TIER_0, lambda: inspector.inspect(product=get_product("P01"), source=DEMO))
    assert record["simulated"] is True
    assert record["overall"] in {"PASS", "REJECT"}
    assert len(record["zones"]) == 18


class _ScrewDetector:
    """A model trained on P02: it knows "screw" and finds the given confidences."""

    weights_path = "models/p02.pt"
    class_names = {"screw"}

    def __init__(self, confidences):
        self.confidences = confidences

    def detect(self, image, confidence_threshold=None):
        from types import SimpleNamespace

        return [
            SimpleNamespace(class_name="screw", confidence=c, box=(10 * i, 10, 20, 20))
            for i, c in enumerate(self.confidences)
            if confidence_threshold is None or c >= confidence_threshold
        ]


def _inspect_p02(detector):
    original = inspector._get_detector
    inspector._get_detector = lambda product=None: detector
    try:
        return _with_capabilities(
            TIER_2,
            lambda: inspector.inspect(
                object(), product=get_product("P02"), source={"kind": "file", "name": "p02.jpg", "url": None}
            ),
        )
    finally:
        inspector._get_detector = original


def test_count_product_photo_is_not_inspected_by_a_model_that_knows_no_screws():
    try:
        _inspect_p02(_CocoDetector())
    except inspector.NotInspected as exc:
        assert "yolov8n.pt" in str(exc), exc
        return
    raise AssertionError("a P02 photo was judged by a model that has never seen a screw")


def test_count_product_counts_whole_frame_detections():
    record = _inspect_p02(_ScrewDetector([0.9, 0.9, 0.9, 0.9]))
    assert record["mode"] == "count"
    assert record["overall"] == "PASS"
    assert record["counts"][0]["found"] == 4
    assert len(record["detections"]) == 4
    assert record["detections"][0]["box"] == {"x": 0, "y": 10, "w": 20, "h": 20}

    short = _inspect_p02(_ScrewDetector([0.9, 0.9, 0.9]))
    assert short["overall"] == "REJECT"
    assert short["counts"][0]["status"] == "MISSING"
    assert "Missing 1" in short["report_text"]


def test_count_product_uses_its_own_accept_threshold():
    # P02 accepts at 0.40, so four screws seen at 0.45 all count.
    record = _inspect_p02(_ScrewDetector([0.45, 0.45, 0.45, 0.45]))
    assert record["min_accept_confidence"] == 0.4
    assert record["overall"] == "PASS"
    assert record["counts"][0]["found"] == 4


def test_count_simulate_demo_runs_and_is_flagged():
    record = _with_capabilities(TIER_0, lambda: inspector.inspect(product=get_product("P02"), source=DEMO))
    assert record["simulated"] is True
    assert record["mode"] == "count"
    assert record["zones"] == []
    assert record["counts"][0]["expected"] == 4


if __name__ == "__main__":
    tests = [value for name, value in list(globals().items()) if name.startswith("test_") and callable(value)]
    for test in tests:
        test()
    print(f"All {len(tests)} tests passed.")
