"""
Tests for api/marks.py — part marks for training (plan Step 7) and the zone-map rewrite.

Run with:
    python tests/test_marks.py
"""

import struct
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config.catalog as catalog  # noqa: E402
from api import marks  # noqa: E402
from config.catalog import get_product  # noqa: E402
from config import settings  # noqa: E402

PHONE = (1844, 4096)
WEBCAM = (1920, 1080)


def _payload(product, changes=None, size=PHONE):
    """Marks for every zone of `product`, on its own zone boxes, with per-zone overrides."""
    zones = [{"zone": z.id, "box": [z.x, z.y, z.w, z.h], "state": "present"} for z in product.zones.values()]
    for zone in zones:
        zone.update((changes or {}).get(zone["zone"], {}))
    return {"image_size": list(size), "zones": zones}


def _rejected(action, fragment):
    try:
        action()
    except marks.MarkError as exc:
        assert fragment in str(exc), f"expected {fragment!r} in {exc}"
        return
    raise AssertionError(f"expected a MarkError mentioning {fragment!r}")


def _in_dir(module, attribute, directory, action):
    """Run `action` with module.attribute pointed at another folder."""
    original = getattr(module, attribute)
    setattr(module, attribute, Path(directory))
    try:
        return action()
    finally:
        setattr(module, attribute, original)


def test_png_and_jpeg_sizes_come_from_the_header():
    with tempfile.TemporaryDirectory() as directory:
        png = Path(directory, "a.png")
        png.write_bytes(b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", 640, 480) + b"\x08\x02\0\0\0")
        jpeg = Path(directory, "b.jpg")
        app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\0" + b"\0" * 9
        frame = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, 1080, 1920, 1) + b"\x01\x11\0"
        jpeg.write_bytes(b"\xff\xd8" + app0 + frame + b"\xff\xd9")
        bmp = Path(directory, "c.bmp")
        bmp.write_bytes(b"BM" + b"\0" * 30)

        assert marks.image_size(png) == (640, 480)
        assert marks.image_size(jpeg) == WEBCAM
        assert marks.image_size(bmp) is None


def test_reference_photo_size():
    path = marks.settings.IMAGES_DIR / "ref_0001.jpg"
    if path.is_file():
        assert marks.image_size(path) == PHONE


def test_marks_round_trip_and_the_photo_list_counts_them():
    product = get_product("P01")
    payload = _payload(product, {"J12": {"state": "missing"}, "J15": {"state": "missing"}})
    with tempfile.TemporaryDirectory() as directory:
        def run():
            saved = marks.save(product, "ref_0005.jpg", payload, PHONE)
            assert saved["image"] == "ref_0005.jpg" and len(saved["zones"]) == 18
            assert marks.load(product, "ref_0005.jpg") == saved
            done = marks.summary(product, "ref_0005.jpg")
            assert done["marked"] and done["missing"] == 2 and done["wrong"] == 0 and not done["outdated"], done
            assert not marks.summary(product, "ref_0004.jpeg")["marked"]

        _in_dir(marks, "MARKS_DIR", directory, run)


def test_incomplete_or_impossible_marks_are_rejected():
    product = get_product("P01")
    partial = _payload(product)
    partial["zones"].pop()
    _rejected(lambda: marks.validate(product, "x.jpg", partial, PHONE), "J18")
    outside = _payload(product, {"J01": {"box": [1800, 10, 60, 60]}})
    _rejected(lambda: marks.validate(product, "x.jpg", outside, PHONE), "outside")
    unnamed = _payload(product, {"J05": {"state": "wrong"}})
    _rejected(lambda: marks.validate(product, "x.jpg", unnamed, PHONE), "J05")
    same_part = _payload(product, {"J05": {"state": "wrong", "actual": "spring_short"}})
    _rejected(lambda: marks.validate(product, "x.jpg", same_part, PHONE), "J05")
    other_size = _payload(product, size=WEBCAM)
    _rejected(lambda: marks.validate(product, "x.jpg", other_size, PHONE), "1844 × 4096")


def test_yolo_labels_skip_missing_parts_and_name_what_is_really_there():
    product = get_product("P01")
    changes = {"J05": {"state": "missing"}, "J04": {"state": "wrong", "actual": "spring_short"}}
    record = marks.validate(product, "x.jpg", _payload(product, changes), PHONE)
    classes = marks.class_names(product)
    assert len(classes) == 13 and classes[0] == "bolt_A", classes

    lines = marks.yolo_lines(product, record)
    assert len(lines) == 17, lines
    first = lines[0].split()
    j01 = product.zones["J01"]
    assert first[0] == "0"
    assert abs(float(first[1]) - (j01.x + j01.w / 2) / PHONE[0]) < 1e-6
    assert abs(float(first[4]) - j01.h / PHONE[1]) < 1e-6
    assert lines[3].split()[0] == str(classes.index("spring_short"))  # J04, the swapped spring


def test_zone_map_rewrites_the_product_and_keeps_the_old_file():
    source = catalog.PRODUCTS_DIR / get_product("P01").source_file
    with tempfile.TemporaryDirectory() as directory:
        Path(directory, source.name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8")

        def run():
            product = get_product("P01")
            payload = {
                "image_size": list(WEBCAM),
                "zones": [
                    {"zone": zone_id, "box": [10 + i * 100, 100, 50, 50], "state": "present"}
                    for i, zone_id in enumerate(product.zones)
                ],
            }
            updated = marks.set_zone_map(product, "good_0001.jpg", payload, WEBCAM)
            assert updated.reference_image == "good_0001.jpg"
            assert updated.reference_resolution == WEBCAM
            assert (updated.zones["J02"].x, updated.zones["J02"].y) == (110, 100)
            assert updated.components == product.components
            vx, vy, vw, vh = updated.view_box
            assert vx >= 0 and vy >= 0 and vx + vw <= WEBCAM[0] and vy + vh <= WEBCAM[1]
            assert len(list(Path(directory, "previous").glob("*.json"))) == 1
            assert '    { "id": "J01", ' in Path(directory, source.name).read_text(encoding="utf-8")

        _in_dir(catalog, "PRODUCTS_DIR", directory, run)


# --- count products (P02) -------------------------------------------------

ADAPTER = (1280, 576)


def _screws(*boxes):
    return {"image_size": list(ADAPTER), "boxes": [{"box": list(b), "label": "screw"} for b in boxes]}


def test_count_marks_round_trip_and_summary_counts_missing_screws():
    product = get_product("P02")
    with tempfile.TemporaryDirectory() as directory:
        def run():
            three = _screws((470, 85, 40, 40), (660, 90, 40, 40), (465, 425, 40, 40))
            record = marks.save(product, "p02_0001.jpg", three, ADAPTER)
            assert record["mode"] == "count"
            assert len(record["boxes"]) == 3
            assert marks.load(product, "p02_0001.jpg")["boxes"] == record["boxes"]
            summary = marks.summary(product, "p02_0001.jpg")
            assert summary["marked"] and not summary["outdated"]
            assert summary["missing"] == 1
            assert summary["boxes"] == 3

            empty = marks.save(product, "p02_0002.jpg", _screws(), ADAPTER)
            assert empty["boxes"] == []
            assert marks.summary(product, "p02_0002.jpg")["missing"] == 4

        _in_dir(marks, "MARKS_DIR", directory, run)


def test_count_marks_are_checked():
    product = get_product("P02")
    _rejected(lambda: marks.validate(product, "a.jpg", {"image_size": list(ADAPTER)}, ADAPTER), "boxes should be a list")
    _rejected(lambda: marks.validate(product, "a.jpg", _screws((1270, 10, 40, 40)), ADAPTER), "runs outside")
    bad_label = {"image_size": list(ADAPTER), "boxes": [{"box": [1, 1, 5, 5], "label": "bolt_A"}]}
    _rejected(lambda: marks.validate(product, "a.jpg", bad_label, ADAPTER), "label must be one of screw")
    _rejected(lambda: marks.validate(product, "a.jpg", _screws(), (640, 480)), "Reload the photo")


def test_count_yolo_labels_come_from_the_boxes():
    product = get_product("P02")
    record = marks.validate(product, "a.jpg", _screws((0, 0, 128, 64), (640, 288, 64, 64)), ADAPTER)
    assert marks.yolo_lines(product, record) == [
        "0 0.050000 0.055556 0.100000 0.111111",
        "0 0.525000 0.555556 0.050000 0.111111",
    ]


def test_count_product_has_no_zone_map():
    product = get_product("P02")
    _rejected(lambda: marks.set_zone_map(product, "a.jpg", _screws(), ADAPTER), "checked by count")



def test_suggest_refuses_without_a_product_model():
    from config.catalog import get_product

    product = get_product("F01")
    original = settings.MODELS_DIR
    with tempfile.TemporaryDirectory() as directory:
        settings.MODELS_DIR = Path(directory)
        try:
            marks.suggest(product, settings.IMAGES_DIR / "f01_ref_0001.jpg")
        except marks.MarkError as exc:
            assert "no model yet" in str(exc), exc
        else:
            raise AssertionError("suggest() should refuse when models/f01.pt is missing")
        finally:
            settings.MODELS_DIR = original


def test_suggest_keeps_only_the_products_classes():
    from types import SimpleNamespace

    from api import capabilities
    from api.capabilities import Capabilities
    from config.catalog import get_product

    photo = settings.IMAGES_DIR / "f01_ref_0001.jpg"
    try:
        import cv2  # noqa: F401
    except ImportError:
        return  # Tier 0: the refusal path is covered above
    if not photo.is_file():
        return

    class _Detector:
        def detect(self, image, confidence_threshold=None):
            return [
                SimpleNamespace(class_name="hex_nut", confidence=0.9, box=(10, 20, 30, 40)),
                SimpleNamespace(class_name="wing_nut", confidence=0.8, box=(1, 2, 3, 4)),
                SimpleNamespace(class_name="flange_bolt", confidence=0.3, box=(5, 6, 7, 8)),
            ]

    product = get_product("F01")
    original_dir, original_detect = settings.MODELS_DIR, capabilities.detect
    with tempfile.TemporaryDirectory() as directory:
        settings.MODELS_DIR = Path(directory)
        model = settings.product_model_path("F01")
        model.write_bytes(b"stand-in")
        marks._suggest_detectors.clear()
        marks._suggest_detectors[f"{model}:{model.stat().st_mtime_ns}"] = _Detector()
        capabilities.detect = lambda: Capabilities(numpy=True, opencv=True, ultralytics=True)
        try:
            result = marks.suggest(product, photo)
        finally:
            settings.MODELS_DIR, capabilities.detect = original_dir, original_detect
            marks._suggest_detectors.clear()
    assert result["model"] == "f01.pt"
    assert [b["label"] for b in result["boxes"]] == ["hex_nut", "flange_bolt"], result
    assert result["boxes"][0]["box"] == [10, 20, 30, 40]


if __name__ == "__main__":
    tests = [value for name, value in list(globals().items()) if name.startswith("test_") and callable(value)]
    for test in tests:
        test()
    print(f"All {len(tests)} tests passed.")
