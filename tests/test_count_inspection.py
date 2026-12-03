"""
Tests for count-mode inspection (inspection/engine.py, run_count_inspection) and count
products in the catalogue. No camera or YOLO needed.

Run with:
    python tests/test_count_inspection.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.catalog import ProductError, get_product, parse_product  # noqa: E402
from config.components import Component  # noqa: E402
from inspection.engine import CountStatus, run_count_inspection  # noqa: E402

SCREW = {"C01": Component("C01", "Back-plate screw", "screw", "screw")}
MIN = 0.5


def _run(detections, expected=4, components=SCREW, match_on="variant"):
    return run_count_inspection(detections, {"C01": expected}, components, MIN, match_on)


def test_all_four_screws_pass():
    result = _run([("screw", 0.9)] * 4)
    assert result.overall_pass
    assert result.count_results[0].found == 4
    assert result.count_results[0].status == CountStatus.PASS


def test_one_screw_missing_is_rejected():
    result = _run([("screw", 0.9)] * 3)
    assert not result.overall_pass
    assert result.count_results[0].status == CountStatus.MISSING
    assert result.count_results[0].found == 3


def test_doubtful_detection_that_would_fill_the_gap_is_low_confidence():
    result = _run([("screw", 0.9)] * 3 + [("screw", 0.3)])
    assert not result.overall_pass
    assert result.count_results[0].status == CountStatus.LOW_CONFIDENCE
    assert result.count_results[0].doubtful == 1


def test_too_many_is_extra_and_rejected():
    result = _run([("screw", 0.9)] * 5)
    assert not result.overall_pass
    assert result.count_results[0].status == CountStatus.EXTRA


def test_other_classes_are_reported_not_counted():
    result = _run([("screw", 0.9)] * 4 + [("fuse", 0.8)])
    assert result.overall_pass
    assert result.unexpected == {"fuse": 1}


def test_components_sharing_a_class_are_counted_together():
    components = {
        "C01": Component("C01", "Upper bolt", "bolt", "bolt_A"),
        "C02": Component("C02", "Lower bolt", "bolt", "bolt_A"),
    }
    result = run_count_inspection([("bolt_A", 0.9)] * 5, {"C01": 3, "C02": 2}, components, MIN)
    assert result.overall_pass
    assert result.count_results[0].expected == 5
    assert result.count_results[0].component_ids == ["C01", "C02"]


def test_category_matching_counts_by_type():
    components = {"C01": Component("C01", "Screw", "screw", "screw_pan_head")}
    result = run_count_inspection([("screw", 0.9)] * 2, {"C01": 2}, components, MIN, "category")
    assert result.overall_pass


def _count_product(**overrides):
    data = {
        "id": "PC",
        "name": "Count part",
        "mode": "count",
        "reference_resolution": [100, 100],
        "components": [{"id": "C1", "name": "Screw", "category": "screw", "variant": "screw"}],
        "counts": [{"component": "C1", "expected": 4}],
    }
    data.update(overrides)
    return data


def _rejected(data, fragment):
    try:
        parse_product(data)
    except ProductError as exc:
        assert fragment in str(exc), f"expected {fragment!r} in {exc}"
        return
    raise AssertionError(f"expected a ProductError mentioning {fragment!r}")


def test_count_product_needs_no_zones():
    product = parse_product(_count_product())
    assert product.is_count
    assert product.zones == {}
    assert product.counts["C1"].expected == 4
    assert product.issues() == []


def test_count_product_rules():
    _rejected(_count_product(counts=[]), "non-empty 'counts'")
    _rejected(_count_product(counts=[{"component": "C9", "expected": 4}]), "not in 'components'")
    _rejected(_count_product(counts=[{"component": "C1", "expected": 0}]), "whole number of 1 or more")
    _rejected(_count_product(mode="pile"), "mode must be one of")
    zones_product = _count_product(mode="zones", zones=[{"id": "J1", "component": "C1", "box": [1, 1, 5, 5]}])
    _rejected(zones_product, "only used when mode")


def test_mettal_stone_adapter_counts_four_screws():
    product = get_product("P02")
    assert product.is_count
    assert {c: n.expected for c, n in product.counts.items()} == {"C01": 4}
    assert product.components["C01"].variant == "screw"
    assert product.issues() == []


def test_accept_confidence_is_per_product():
    from config import settings

    assert get_product("P02").min_accept == 0.4
    assert get_product("P01").min_accept == settings.MIN_ACCEPT_CONFIDENCE
    assert parse_product(_count_product(accept_confidence=0.35)).min_accept == 0.35
    for bad in (0, 1, 1.5, -0.2, "0.4", True):
        _rejected(_count_product(accept_confidence=bad), "accept_confidence must be a number between 0 and 1")
