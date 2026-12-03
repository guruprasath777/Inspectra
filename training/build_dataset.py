"""
Dataset builder — Step 8 of the plan, part 1: turn a product's marks into a YOLO dataset.

Reads every marked photo in data/annotations/<product>/ (made on the console's Mark page),
writes YOLO labels with api/marks.py's yolo_lines, splits the photos into train / val / test
and writes data.yaml:

    datasets/<product>/
      images/{train,val,test}/<photo>
      labels/{train,val,test}/<photo stem>.txt
      data.yaml
      split.json            which photo went where, so the held-out test set stays held out

Usage:
    python training/build_dataset.py --product P02
    python training/build_dataset.py --product P02 --split 70 15 15 --exclude p02_ref_

The split is decided by a hash of each photo's name, so a photo keeps its split when more
photos are added and the dataset is rebuilt: the test photos are never trained on. Stdlib
only, so it runs on a bare interpreter.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api import marks  # noqa: E402
from config import settings  # noqa: E402
from config.catalog import Product, get_product  # noqa: E402

DATASETS_DIR = settings.PROJECT_ROOT / "datasets"
SPLITS = ("train", "val", "test")


def split_for(name: str, shares: tuple[int, int, int]) -> str:
    """train / val / test for a photo, from a stable hash of its name."""
    bucket = int(hashlib.sha1(name.encode("utf-8")).hexdigest(), 16) % sum(shares)
    if bucket < shares[0]:
        return "train"
    if bucket < shares[0] + shares[1]:
        return "val"
    return "test"


def marked_photos(product: Product, exclude: list[str]) -> list[tuple[str, dict]]:
    """(photo name, marks record) for every usable marked photo of the product."""
    folder = marks.MARKS_DIR / product.id
    found = []
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        name = path.name[: -len(".json")]
        if any(name.startswith(prefix) for prefix in exclude):
            continue
        record = marks.load(product, name)
        if record is None or (product.is_count and record.get("mode") != "count"):
            print(f"  skip {name}: marked before the product's checklist changed — re-mark it")
            continue
        if not (settings.IMAGES_DIR / name).is_file():
            print(f"  skip {name}: the photo is no longer in data/images")
            continue
        found.append((name, record))
    return found


def build(product: Product, shares: tuple[int, int, int], exclude: list[str], out: Path) -> dict:
    photos = marked_photos(product, exclude)
    if not photos:
        raise SystemExit(
            f"No marked photos for {product.id} in data/annotations/{product.id}/. Mark some on the Mark page first."
        )

    if out.exists():
        shutil.rmtree(out)
    for split in SPLITS:
        (out / "images" / split).mkdir(parents=True)
        (out / "labels" / split).mkdir(parents=True)

    classes = marks.class_names(product)
    assignment: dict[str, list[str]] = {split: [] for split in SPLITS}
    boxes = {split: 0 for split in SPLITS}
    for name, record in photos:
        split = split_for(name, shares)
        lines = marks.yolo_lines(product, record)
        shutil.copy2(settings.IMAGES_DIR / name, out / "images" / split / name)
        (out / "labels" / split / f"{Path(name).stem}.txt").write_text(
            "\n".join(lines) + ("\n" if lines else ""), encoding="utf-8"
        )
        assignment[split].append(name)
        boxes[split] += len(lines)

    # A split with no photos would make Ultralytics stop; fall back to validating on train.
    val = "images/val" if assignment["val"] else "images/train"
    yaml = [
        f"# YOLO dataset for {product.id} · {product.name}, built by training/build_dataset.py",
        f"path: {out.as_posix()}",
        "train: images/train",
        f"val: {val}",
    ]
    if assignment["test"]:
        yaml.append("test: images/test")
    yaml.append("names:")
    yaml += [f"  {index}: {name}" for index, name in enumerate(classes)]
    (out / "data.yaml").write_text("\n".join(yaml) + "\n", encoding="utf-8")

    summary = {
        "product_id": product.id,
        "classes": classes,
        "shares": list(shares),
        "photos": assignment,
        "boxes": boxes,
    }
    (out / "split.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--product", required=True, help="Product id, e.g. P02")
    parser.add_argument("--split", type=int, nargs=3, default=(70, 15, 15), metavar=("TRAIN", "VAL", "TEST"))
    parser.add_argument(
        "--exclude",
        nargs="*",
        default=[],
        help="Skip photos whose names start with these prefixes, e.g. reference shots kept for checking",
    )
    parser.add_argument("--out", type=Path, default=None, help="Output folder (default: datasets/<product>)")
    args = parser.parse_args()

    product = get_product(args.product)
    out = args.out or DATASETS_DIR / product.id.lower()
    summary = build(product, tuple(args.split), args.exclude, out)

    print(f"Dataset for {product.id} · {product.name} written to {out}")
    print(f"  classes: {', '.join(summary['classes'])}")
    for split in SPLITS:
        print(f"  {split:5}  {len(summary['photos'][split]):4} photos  {summary['boxes'][split]:5} boxes")
    if not summary["photos"]["val"]:
        print("  ! no validation photos yet — training will validate on the training set; add more photos")
    print(f"Next: python training/train.py --product {product.id}")


if __name__ == "__main__":
    main()
