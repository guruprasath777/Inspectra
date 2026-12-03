"""
Unit tests for the inspection engine — no camera or YOLO needed, since the
engine takes plain (detected_class, confidence) tuples per zone.

The catalogue here is a local fixture, so these tests don't break when a
product file in config/products/ changes.

Run with:
    python -m pytest tests/test_inspection_engine.py -v
or simply:
    python tests/test_inspection_engine.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.components import Component  # noqa: E402
from inspection.engine import ZoneStatus, run_inspection  # noqa: E402

COMPONENTS = {
    "C01": Component("C01", "Top joint pivot bolt", "bolt", "bolt_A"),
    "C02": Component("C02", "Lower arm spring", "spring", "spring_short"),
    "C03": Component("C03", "Base joint pivot bolt", "bolt", "bolt_A"),
}
EXPECTED = {
    "J1": "C01",  # bolt_A
    "J2": "C02",  # spring_short
}
MIN_CONF = 0.5


def _run(zone_detections, expected=EXPECTED, match_on="variant"):
    return run_inspection(zone_detections, expected, COMPONENTS, MIN_CONF, match_on)


def _zone(result, zone_id):
    return next(z for z in result.zone_results if z.zone_id == zone_id)


def test_all_pass():
    result = _run({"J1": ("bolt_A", 0.9), "J2": ("spring_short", 0.8)})
    assert result.overall_pass is True
    assert all(z.status == ZoneStatus.PASS for z in result.zone_results)


def test_missing_component():
    result = _run({"J1": ("bolt_A", 0.9), "J2": (None, None)})
    assert result.overall_pass is False
    assert _zone(result, "J2").status == ZoneStatus.MISSING


def test_zone_without_any_detection_counts_as_missing():
    result = _run({"J1": ("bolt_A", 0.9)})
    assert _zone(result, "J2").status == ZoneStatus.MISSING


def test_wrong_kind_of_component():
    result = _run({"J1": ("bolt_A", 0.9), "J2": ("bolt_A", 0.9)})
    assert result.overall_pass is False
    assert _zone(result, "J2").status == ZoneStatus.WRONG_COMPONENT


def test_low_confidence():
    result = _run({"J1": ("bolt_A", 0.9), "J2": ("spring_short", 0.2)})
    assert result.overall_pass is False
    assert _zone(result, "J2").status == ZoneStatus.LOW_CONFIDENCE


def test_wrong_variant_of_the_right_kind_fails():
    # §14: the long spring in the short spring's place is the wrong component.
    result = _run({"J1": ("bolt_A", 0.9), "J2": ("spring_long", 0.95)})
    assert result.overall_pass is False
    assert _zone(result, "J2").status == ZoneStatus.WRONG_COMPONENT


def test_category_level_accepts_any_part_of_the_right_kind():
    # What a generic pretrained detector can do: it only says "spring".
    result = _run({"J1": ("bolt", 0.9), "J2": ("spring", 0.95)}, match_on="category")
    assert result.overall_pass is True
    assert result.match_on == "category"


def test_one_variant_expected_in_several_zones():
    # Identical pivot bolts at two joints are both bolt_A.
    result = _run({"J1": ("bolt_A", 0.9), "J3": ("bolt_A", 0.88)}, expected={"J1": "C01", "J3": "C03"})
    assert result.overall_pass is True


def test_detected_class_is_compared_without_case_or_padding():
    result = _run({"J1": (" Bolt_A", 0.9), "J2": ("SPRING_SHORT", 0.8)})
    assert result.overall_pass is True


def test_unknown_match_level_is_rejected():
    try:
        _run({"J1": ("bolt_A", 0.9), "J2": ("spring_short", 0.8)}, match_on="exact")
    except ValueError:
        return
    raise AssertionError("an unknown match level should raise ValueError")


if __name__ == "__main__":
    tests = [value for name, value in list(globals().items()) if name.startswith("test_") and callable(value)]
    for test in tests:
        test()
    print(f"All {len(tests)} tests passed.")
