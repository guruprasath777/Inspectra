"""
Tests for training/build_merged.py — public sets merge onto shared class names, a photo that
two Roboflow sets share is taken only once, and --classes keeps only the chosen classes.

Run with:
    python tests/test_build_merged.py
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from training import build_merged  # noqa: E402


def _roboflow_set(root: Path, name: str, names: list[str], photos: dict[str, list[str]]) -> None:
    """A fake Roboflow export: data.yaml plus train/images + train/labels."""
    folder = root / name
    (folder / "train" / "images").mkdir(parents=True)
    (folder / "train" / "labels").mkdir(parents=True)
    (folder / "data.yaml").write_text("names: [" + ", ".join(names) + "]\n", encoding="utf-8")
    for photo, lines in photos.items():
        (folder / "train" / "images" / f"{photo}.jpg").write_bytes(b"jpg")
        (folder / "train" / "labels" / f"{photo}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _build(public: Path, out: Path, keep=None):
    original = build_merged.PUBLIC
    build_merged.PUBLIC = public
    try:
        return build_merged.build(out, dry_run=False, keep=keep)
    finally:
        build_merged.PUBLIC = original


def test_labels_map_onto_shared_names():
    assert build_merged.CLASSES[build_merged.shared_class("Hex Nut")] == "nut"
    assert build_merged.CLASSES[build_merged.shared_class("lock_washer")] == "washer"
    assert build_merged.CLASSES[build_merged.shared_class("wing-nut")] == "wing_nut"
    assert build_merged.CLASSES[build_merged.shared_class("missing-screw")] == "screw_hole"
    assert build_merged.shared_class("spring") is None


def test_a_photo_shared_by_two_sets_is_taken_once():
    with tempfile.TemporaryDirectory() as directory:
        public, out = Path(directory, "public"), Path(directory, "out")
        box = "0 0.5 0.5 0.2 0.2"
        _roboflow_set(public, "a_set", ["nut"], {"IMG_1_jpg.rf.aaa": [box], "IMG_2_jpg.rf.bbb": [box]})
        _roboflow_set(public, "b_set", ["Hex Nut"], {"IMG_1_jpg.rf.ccc": [box], "IMG_9_jpg.rf.ddd": [box]})
        summary = _build(public, out)
        assert summary["sources"]["a_set"]["photos"] == 2
        assert summary["sources"]["b_set"]["photos"] == 1
        assert summary["sources"]["b_set"]["duplicates_skipped"] == 1
        assert sum(summary["photos"].values()) == 3


def test_unlabelled_photos_and_photos_with_unknown_labels_are_skipped():
    with tempfile.TemporaryDirectory() as directory:
        public, out = Path(directory, "public"), Path(directory, "out")
        _roboflow_set(
            public,
            "s",
            ["nut", "undefined"],
            {"good": ["0 0.5 0.5 0.1 0.1"], "blank": [], "odd": ["0 0.5 0.5 0.1 0.1", "1 0.2 0.2 0.1 0.1"]},
        )
        summary = _build(public, out)
        source = summary["sources"]["s"]
        assert source["photos"] == 1, source
        assert source["empty_skipped"] == 1 and source["unmapped_skipped"] == 1, source


def test_classes_option_keeps_only_chosen_classes_and_renumbers():
    with tempfile.TemporaryDirectory() as directory:
        public, out = Path(directory, "public"), Path(directory, "out")
        _roboflow_set(public, "s", ["hole", "washer"], {"p_jpg.rf.x": ["0 0.5 0.5 0.1 0.1", "1 0.2 0.2 0.1 0.1"]})
        summary = _build(public, out, keep=["washer"])
        assert summary["classes"] == ["washer"]
        assert summary["sources"]["s"]["kept"] == {"washer": 1}
        label = next((out / "labels").rglob("*.txt")).read_text(encoding="utf-8").split()
        assert label[0] == "0" and len(label) == 5, label
        assert "0: washer" in (out / "data.yaml").read_text(encoding="utf-8")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print(f"ok  {name}")
