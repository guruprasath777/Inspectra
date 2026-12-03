"""
Tests for training/build_dataset.py — marks become a YOLO dataset, and a photo's split
never changes when more photos are added.

Run with:
    python tests/test_build_dataset.py
"""

import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api import marks  # noqa: E402
from config import settings  # noqa: E402
from config.catalog import get_product  # noqa: E402
from training import build_dataset  # noqa: E402

ADAPTER = (1280, 576)


def test_split_is_stable_and_roughly_proportional():
    names = [f"p02_{i:04d}.jpg" for i in range(400)]
    first = {name: build_dataset.split_for(name, (70, 15, 15)) for name in names}
    assert first == {name: build_dataset.split_for(name, (70, 15, 15)) for name in names}
    train = sum(1 for split in first.values() if split == "train")
    assert 240 < train < 320, train


def test_marks_become_a_yolo_dataset():
    product = get_product("P02")
    photo = settings.IMAGES_DIR / "p02_ref_0001.jpg"
    if not photo.is_file():
        return
    with tempfile.TemporaryDirectory() as directory:
        original = marks.MARKS_DIR
        marks.MARKS_DIR = Path(directory, "annotations")
        try:
            data = {"image_size": list(ADAPTER), "boxes": [{"box": [470, 85, 40, 40], "label": "screw"}] * 4}
            marks.save(product, photo.name, data, ADAPTER)
            out = Path(directory, "dataset")
            summary = build_dataset.build(product, (70, 15, 15), [], out)
        finally:
            marks.MARKS_DIR = original

        split = build_dataset.split_for(photo.name, (70, 15, 15))
        assert summary["photos"][split] == [photo.name]
        assert summary["classes"] == ["screw"]
        label = (out / "labels" / split / "p02_ref_0001.txt").read_text(encoding="utf-8").splitlines()
        assert len(label) == 4 and label[0].startswith("0 ")
        assert (out / "images" / split / photo.name).is_file()
        yaml = (out / "data.yaml").read_text(encoding="utf-8")
        assert "  0: screw" in yaml
        shutil.rmtree(out)
