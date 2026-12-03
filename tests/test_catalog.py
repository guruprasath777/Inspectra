"""
Tests for the product catalogue (config/catalog.py) and the product files in
config/products/.

Run with:
    python tests/test_catalog.py
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config.catalog as catalog  # noqa: E402
from config.catalog import ProductError, get_product, load_catalog, parse_product  # noqa: E402


def _minimal(**overrides):
    data = {
        "id": "PX",
        "name": "Test part",
        "reference_resolution": [100, 100],
        "components": [{"id": "C1", "name": "Bolt", "category": "bolt", "variant": "bolt_A"}],
        "zones": [{"id": "J1", "component": "C1", "box": [10, 10, 20, 20]}],
    }
    data.update(overrides)
    return data


def _assert_rejected(data, fragment):
    try:
        parse_product(data)
    except ProductError as exc:
        assert fragment in str(exc), f"expected {fragment!r} in {exc}"
        return
    raise AssertionError(f"expected a ProductError mentioning {fragment!r}")


def _in_products_dir(directory, action):
    """Run `action` with the catalogue pointed at another folder."""
    original = catalog.PRODUCTS_DIR
    catalog.PRODUCTS_DIR = Path(directory)
    try:
        return action()
    finally:
        catalog.PRODUCTS_DIR = original


def test_catalogue_loads_without_errors():
    loaded = load_catalog()
    assert loaded.errors == [], loaded.errors
    assert "P01" in loaded.products


def test_first_product_is_the_default():
    assert get_product().id == next(iter(load_catalog().products))


def test_brolaviya_tripod_checklist():
    product = get_product("P01")
    assert product.name == "Brolaviya tripod"
    assert len(product.zones) == 18
    assert len(product.components) == 18
    label = product.components[product.zones["J18"].component_id]
    assert (label.category, label.variant) == ("label", "brolaviya_label")


def test_brolaviya_tripod_variants():
    product = get_product("P01")

    def variants(category):
        return {c.variant for c in product.components.values() if c.category == category}

    # Six identical pivot bolts; the springs and the knobs are look-alikes (§14).
    assert sum(1 for c in product.components.values() if c.category == "bolt") == 6
    assert variants("bolt") == {"bolt_A"}
    assert variants("spring") == {"spring_long", "spring_short"}
    assert variants("knob") == {"knob_wing", "knob_lobed"}


def test_brolaviya_tripod_zones_fit_and_every_component_is_used():
    product = get_product("P01")
    problems = [issue for issue in product.issues() if "zone" in issue or "component" in issue]
    assert problems == [], problems


def test_dangling_component_reference_is_an_error():
    _assert_rejected(_minimal(zones=[{"id": "J1", "component": "C9", "box": [0, 0, 5, 5]}]), "C9")


def test_duplicate_zone_id_is_an_error():
    zone = {"id": "J1", "component": "C1", "box": [0, 0, 5, 5]}
    _assert_rejected(_minimal(zones=[zone, dict(zone)]), "used twice")


def test_box_needs_four_whole_numbers():
    _assert_rejected(_minimal(zones=[{"id": "J1", "component": "C1", "box": [0, 0, 5]}]), "4 whole numbers")


def test_unknown_match_level_is_an_error():
    _assert_rejected(_minimal(match_on="exact"), "match_on")


def test_unused_component_and_out_of_frame_box_are_reported():
    product = parse_product(
        _minimal(
            components=[
                {"id": "C1", "name": "Bolt", "category": "bolt", "variant": "bolt_A"},
                {"id": "C2", "name": "Spare nut", "category": "nut", "variant": "nut_A"},
            ],
            zones=[{"id": "J1", "component": "C1", "box": [90, 90, 20, 20]}],
        )
    )
    issues = product.issues()
    assert any(issue.get("component") == "C2" for issue in issues), issues
    assert any(issue.get("zone") == "J1" for issue in issues), issues


def test_edited_product_file_is_reloaded_without_restart():
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "p50_test.json"
        path.write_text(json.dumps(_minimal(id="P50", name="Before")), encoding="utf-8")
        assert _in_products_dir(directory, lambda: get_product("P50").name) == "Before"

        path.write_text(json.dumps(_minimal(id="P50", name="After the edit")), encoding="utf-8")
        assert _in_products_dir(directory, lambda: get_product("P50").name) == "After the edit"


def test_broken_file_is_reported_and_the_others_still_load():
    with tempfile.TemporaryDirectory() as directory:
        Path(directory, "p50_good.json").write_text(json.dumps(_minimal(id="P50")), encoding="utf-8")
        Path(directory, "p51_broken.json").write_text("{ not json", encoding="utf-8")
        loaded = _in_products_dir(directory, load_catalog)
        assert list(loaded.products) == ["P50"], loaded.products
        assert len(loaded.errors) == 1 and "p51_broken.json" in loaded.errors[0], loaded.errors


if __name__ == "__main__":
    tests = [value for name, value in list(globals().items()) if name.startswith("test_") and callable(value)]
    for test in tests:
        test()
    print(f"All {len(tests)} tests passed.")
