"""
Public screw dataset — merge the downloaded public datasets into one YOLO dataset.

    python training/build_public.py

Sources (in datasets/public/, both CC-BY-4.0 — credit them if the model is shipped):
  zenodo_screw/   Zenodo 19689558 "Component Detection Dataset", Screw Detection export.
                  YOLOv8 labels, classes missing-screw and screw.
  fraunhofer/     Zenodo 17173803 "Image dataset for AI-based screw detection" (Fraunhofer IPA).
                  LabelMe rectangles on 1920x1080 photos of vacuum-cleaner undersides.

Output, datasets/screws_public/:
  images/{train,val,test}/, labels/{train,val,test}/, data.yaml, split.json
  classes: 0 screw, 1 screw_hole (an empty hole where a screw goes)

Every source label is mapped by name: anything naming a hole or a missing screw becomes
screw_hole; anything else naming a screw becomes screw; other labels are reported and dropped.
The split is a stable hash of each photo's name (training/build_dataset.py), so test photos
stay held out when the dataset is rebuilt.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import settings  # noqa: E402
from training.build_dataset import split_for  # noqa: E402

PUBLIC = settings.PROJECT_ROOT / "datasets" / "public"
CLASSES = ["screw", "screw_hole"]


def class_for(label: str) -> int | None:
    name = label.strip().lower().replace("_", "-").replace(" ", "-")
    if "hole" in name or "missing" in name:
        return 1
    if "screw" in name:
        return 0
    return None


def from_zenodo(folder: Path, dropped: Counter):
    """(image path, [(class, cx, cy, w, h)]) for every labelled image of the Roboflow export."""
    names = {}
    yaml = folder / "data.yaml"
    for line in yaml.read_text(encoding="utf-8").splitlines() if yaml.is_file() else []:
        if line.strip().startswith("names:") and "[" in line:
            names = {i: n.strip(" '\"") for i, n in enumerate(line.split("[", 1)[1].rstrip("]").split(","))}
    for labels in sorted(folder.glob("*/labels/*.txt")):
        images = list(labels.parent.parent.glob(f"images/{labels.stem}.*"))
        if not images:
            continue
        boxes = []
        for line in labels.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) != 5:
                continue
            source = names.get(int(parts[0]), parts[0])
            cls = class_for(source)
            if cls is None:
                dropped[f"zenodo:{source}"] += 1
                continue
            boxes.append((cls, *map(float, parts[1:])))
        yield images[0], boxes


def from_labelme(folder: Path, dropped: Counter):
    """(image path, [(class, cx, cy, w, h)]) for every LabelMe JSON with its image beside it."""
    for path in sorted(folder.rglob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        image = path.with_name(data.get("imagePath") or f"{path.stem}.png")
        if not image.is_file():
            continue
        width, height = data["imageWidth"], data["imageHeight"]
        boxes = []
        for shape in data.get("shapes", []):
            cls = class_for(shape.get("label", ""))
            if cls is None or shape.get("shape_type") not in ("rectangle", "polygon"):
                dropped[f"fraunhofer:{shape.get('label')}"] += 1
                continue
            xs = [p[0] for p in shape["points"]]
            ys = [p[1] for p in shape["points"]]
            left, right = max(0.0, min(xs)), min(float(width), max(xs))
            top, bottom = max(0.0, min(ys)), min(float(height), max(ys))
            if right - left < 1 or bottom - top < 1:
                continue
            boxes.append(
                (cls, (left + right) / 2 / width, (top + bottom) / 2 / height, (right - left) / width, (bottom - top) / height)
            )
        yield image, boxes


def build(out: Path, shares: tuple[int, int, int]) -> dict:
    sources = []
    if (PUBLIC / "zenodo_screw").is_dir():
        sources.append(("zenodo", from_zenodo, PUBLIC / "zenodo_screw"))
    if (PUBLIC / "fraunhofer").is_dir():
        sources.append(("fraunhofer", from_labelme, PUBLIC / "fraunhofer"))
    if not sources:
        raise SystemExit("No public datasets in datasets/public/. Download and unpack them first.")

    if out.exists():
        shutil.rmtree(out)
    for split in ("train", "val", "test"):
        (out / "images" / split).mkdir(parents=True)
        (out / "labels" / split).mkdir(parents=True)

    dropped: Counter = Counter()
    photos = {s: 0 for s in ("train", "val", "test")}
    boxes = {s: Counter() for s in ("train", "val", "test")}
    per_source: Counter = Counter()
    for source, reader, folder in sources:
        for image, found in reader(folder, dropped):
            name = f"{source}_{image.stem}{image.suffix.lower()}"
            split = split_for(name, shares)
            shutil.copy2(image, out / "images" / split / name)
            lines = [f"{c} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}" for c, cx, cy, w, h in found]
            (out / "labels" / split / f"{Path(name).stem}.txt").write_text(
                "\n".join(lines) + ("\n" if lines else ""), encoding="utf-8"
            )
            photos[split] += 1
            per_source[source] += 1
            for c, *_ in found:
                boxes[split][CLASSES[c]] += 1

    (out / "data.yaml").write_text(
        "# Public screw dataset, built by training/build_public.py (sources: CC-BY-4.0)\n"
        f"path: {out.as_posix()}\ntrain: images/train\nval: images/val\ntest: images/test\nnames:\n"
        + "".join(f"  {i}: {n}\n" for i, n in enumerate(CLASSES)),
        encoding="utf-8",
    )
    summary = {
        "classes": CLASSES,
        "photos": photos,
        "boxes": {s: dict(c) for s, c in boxes.items()},
        "per_source": dict(per_source),
        "dropped_labels": dict(dropped),
    }
    (out / "split.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--split", type=int, nargs=3, default=(85, 10, 5), metavar=("TRAIN", "VAL", "TEST"))
    parser.add_argument("--out", type=Path, default=settings.PROJECT_ROOT / "datasets" / "screws_public")
    args = parser.parse_args()
    summary = build(args.out, tuple(args.split))
    print(f"Public screw dataset written to {args.out}")
    print(f"  from: {summary['per_source']}")
    for split in ("train", "val", "test"):
        print(f"  {split:5} {summary['photos'][split]:5} photos  {summary['boxes'][split]}")
    if summary["dropped_labels"]:
        print(f"  labels dropped (not a screw or hole): {summary['dropped_labels']}")


if __name__ == "__main__":
    main()
