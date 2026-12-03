"""
Merged fastener dataset — every public dataset in datasets/public/, mapped onto one shared set
of part names, for the general model the Identify tab uses.

    python training/build_merged.py            # writes datasets/fasteners_merged/
    python training/build_merged.py --dry-run  # only reports what each source's labels map to

Why a shared set: the sources name parts differently. The public screw sets say "screw"; the
synthetic set splits screws into wood_screw and socket_cap_screw; a Roboflow set may say
"Screw", "bolt_m6", "nut"... Merged as-is, the same part would be right under one name and wrong
under another. So every source label is mapped by name onto:

    0 screw       any screw: wood, machine, socket cap, Phillips, Torx...
    1 bolt        hex and other bolts
    2 nut         hex and other nuts (not wing nuts)
    3 wing_nut
    4 washer      flat, spring and other washers
    5 screw_hole  an empty hole where a screw goes (from the screw sets)

A label that maps to none of these is dropped and reported. Sources are read from
datasets/public/:
  - any folder with a data.yaml (YOLO / Roboflow export), splits from its own folders
  - fraunhofer/ (LabelMe JSON)
Images keep the split their source gave them where it has one (Roboflow train/valid/test),
else a stable hash of the name (training/build_dataset.py).

Roboflow exports dropped as .zip files into datasets/public/downloads/ are unpacked into their own
folder first. Many Roboflow sets are forks of each other, so the same photo turns up under several
names: a photo whose original name (the part before Roboflow's ".rf.<hash>") was already taken from
an earlier source is skipped, so one photo can't sit in train in one set and in test in another.

    --classes screw,bolt,nut,wing_nut,washer   keep only these (others become background)
    --skip fraunhofer,zenodo_screw              leave whole sources out
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import settings  # noqa: E402
from training.build_dataset import split_for  # noqa: E402

PUBLIC = settings.PROJECT_ROOT / "datasets" / "public"
CLASSES = ["screw", "bolt", "nut", "wing_nut", "washer", "screw_hole"]
SHARES = (80, 12, 8)


def shared_class(label: str) -> int | None:
    """The shared class for a source label, by name; None when it is no fastener we know."""
    name = re.sub(r"[^a-z]+", " ", label.lower()).strip()
    words = set(name.split())
    if "hole" in words or "missing" in words or "empty" in words:
        return 5
    if "wing" in words and ("nut" in words or "nuts" in words):
        return 3
    if words & {"nut", "nuts", "locknut", "hexnut"} or name.endswith("nut"):
        return 2
    if words & {"washer", "washers"} or "washer" in name:
        return 4
    if words & {"bolt", "bolts"} or "bolt" in name:
        return 1
    if words & {"screw", "screws"} or "screw" in name:
        return 0
    return None


def _yaml_names(path: Path) -> dict[int, str]:
    """Class names from a data.yaml, either `names: [a, b]` or a `names:` block of `0: a` lines."""
    text = path.read_text(encoding="utf-8")
    inline = re.search(r"^names:\s*\[(.*?)\]", text, re.M | re.S)
    if inline:
        return {i: n.strip().strip("'\"") for i, n in enumerate(inline.group(1).split(",")) if n.strip()}
    names: dict[int, str] = {}
    block = re.search(r"^names:\s*\n((?:[ \t]+.*\n?)+)", text, re.M)
    for line in (block.group(1).splitlines() if block else []):
        m = re.match(r"\s*(\d+)\s*:\s*(.+)", line) or re.match(r"\s*-\s*(.+)", line)
        if m and len(m.groups()) == 2:
            names[int(m.group(1))] = m.group(2).strip().strip("'\"")
        elif m:
            names[len(names)] = m.group(1).strip().strip("'\"")
    return names


SPLIT_NAMES = {"train": "train", "valid": "val", "val": "val", "validation": "val", "test": "test"}


def yolo_source(folder: Path, report: dict):
    """(image, split or None, boxes) for a YOLO / Roboflow export with a data.yaml."""
    names = _yaml_names(folder / "data.yaml")
    report["names"] = names
    report["map"] = {n: (CLASSES[c] if (c := shared_class(n)) is not None else None) for n in names.values()}
    for labels in sorted(p for p in folder.rglob("*.txt") if "labels" in p.parent.parts):
        # The images sit where the labels do with "labels" swapped for "images": Roboflow's
        # train/labels/ -> train/images/, and the plain YOLO labels/train/ -> images/train/.
        parts = list(labels.parent.parts)
        at = len(parts) - 1 - parts[::-1].index("labels")
        image_dir = Path(*parts[:at], "images", *parts[at + 1 :])
        images = [p for p in image_dir.glob(f"{labels.stem}.*") if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".bmp", ".webp"}]
        if not images:
            continue
        split = next((SPLIT_NAMES[p.name] for p in labels.parents if p.name in SPLIT_NAMES), None)
        boxes, unknown = [], False
        for line in labels.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) < 5:
                continue
            source = names.get(int(float(parts[0])), parts[0])
            cls = shared_class(source)
            if cls is None:
                report["dropped"][source] += 1
                unknown = True
                continue
            if len(parts) > 5:  # a polygon (segmentation export): use its bounding box
                xs, ys = list(map(float, parts[1::2])), list(map(float, parts[2::2]))
                cx, cy, w, h = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, max(xs) - min(xs), max(ys) - min(ys)
            else:
                cx, cy, w, h = map(float, parts[1:5])
            boxes.append((cls, cx, cy, w, h))
            report["read"][CLASSES[cls]] += 1
        # A photo with a label we can't map may show a fastener under an odd name ("undefined"):
        # left unboxed it would teach "this is background", so it is skipped (boxes None).
        yield images[0], split, (None if unknown else boxes)


def labelme_source(folder: Path, report: dict):
    """(image, None, boxes) for the Fraunhofer LabelMe files."""
    seen = set()
    for path in sorted(folder.rglob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        image = path.with_name(data.get("imagePath") or f"{path.stem}.png")
        if not image.is_file():
            continue
        width, height = data["imageWidth"], data["imageHeight"]
        boxes, unknown = [], False
        for shape in data.get("shapes", []):
            label = shape.get("label", "")
            seen.add(label)
            cls = shared_class(label)
            if cls is None:
                report["dropped"][label] += 1
                unknown = True
                continue
            xs = [p[0] for p in shape["points"]]
            ys = [p[1] for p in shape["points"]]
            left, right = max(0.0, min(xs)), min(float(width), max(xs))
            top, bottom = max(0.0, min(ys)), min(float(height), max(ys))
            if right - left < 1 or bottom - top < 1:
                continue
            boxes.append((cls, (left + right) / 2 / width, (top + bottom) / 2 / height, (right - left) / width, (bottom - top) / height))
            report["read"][CLASSES[cls]] += 1
        yield image, None, (None if unknown else boxes)
    report["map"] = {n: (CLASSES[c] if (c := shared_class(n)) is not None else None) for n in sorted(seen)}


def unpack_downloads() -> list[str]:
    """Unpack Roboflow-style zips in downloads/ (those with a data.yaml) into public/<zip name>/."""
    unpacked = []
    downloads = PUBLIC / "downloads"
    # downloads/.unpacked lists archives already unpacked (by hand or here), one name per line.
    ledger = downloads / ".unpacked"
    done = set(ledger.read_text(encoding="utf-8").split()) if ledger.is_file() else set()
    for archive in sorted(downloads.glob("*.zip")) if downloads.is_dir() else []:
        target = PUBLIC / re.sub(r"[^A-Za-z0-9_-]+", "_", archive.stem).strip("_").lower()
        if archive.name in done or target.exists():
            continue
        with zipfile.ZipFile(archive) as z:
            if not any(Path(n).name == "data.yaml" for n in z.namelist()):
                continue
            z.extractall(target)  # zipfile drops absolute paths and ".." parts
        # A zip that wraps everything in one top folder: lift data.yaml's folder up to target.
        yaml = next(target.rglob("data.yaml"))
        if yaml.parent != target:
            for item in yaml.parent.iterdir():
                shutil.move(str(item), target / item.name)
        unpacked.append(target.name)
        with ledger.open("a", encoding="utf-8") as f:
            f.write(archive.name + "\n")
    return unpacked


def original_name(image: Path) -> str:
    """The photo's name before Roboflow renamed it: "IMG_12_jpg.rf.ab12.jpg" -> "img_12_jpg"."""
    return image.name.split(".rf.")[0].lower() if ".rf." in image.name else ""


def sources(skip: set[str] = frozenset()) -> list[tuple[str, object, Path]]:
    found = []
    for folder in sorted(p for p in PUBLIC.iterdir() if p.is_dir()) if PUBLIC.is_dir() else []:
        if folder.name == "downloads" or folder.name in skip:
            continue
        if (folder / "data.yaml").is_file():
            found.append((folder.name, yolo_source, folder))
        elif any(folder.rglob("*.json")):
            found.append((folder.name, labelme_source, folder))
    return found


def build(out: Path, dry_run: bool, keep: list[str] | None = None, skip: set[str] = frozenset()) -> dict:
    keep = keep or list(CLASSES)
    unknown = [k for k in keep if k not in CLASSES]
    if unknown:
        raise SystemExit(f"Unknown class(es) {unknown}; choose from {CLASSES}")
    new_id = {CLASSES.index(k): i for i, k in enumerate(keep)}
    found = sources(skip)
    if not found:
        raise SystemExit(f"No datasets in {PUBLIC}. Unpack them there first.")
    if not dry_run:
        if out.exists():
            shutil.rmtree(out)
        for split in ("train", "val", "test"):
            (out / "images" / split).mkdir(parents=True)
            (out / "labels" / split).mkdir(parents=True)

    reports = {}
    totals = {s: Counter() for s in ("train", "val", "test")}
    photos = Counter()
    taken: dict[str, str] = {}  # original photo name -> the source it was taken from
    for name, reader, folder in found:
        report = {"read": Counter(), "kept": Counter(), "dropped": Counter(), "photos": 0, "duplicates": 0, "unmapped": 0, "empty": 0}
        for image, split, boxes in reader(folder, report):
            if boxes is None:  # it has a label we can't map: see yolo_source
                report["unmapped"] += 1
                continue
            if not boxes:
                # No labels at all. In public sets that is usually a photo nobody labelled, not
                # one with no fasteners (Fastener Object Detection: screws in plain view), so it
                # would teach "screw = background". True negatives come from our own photos.
                report["empty"] += 1
                continue
            original = original_name(image)
            if original and taken.setdefault(original, name) != name:
                report["duplicates"] += 1
                continue
            boxes = [(new_id[c], *rest) for c, *rest in boxes if c in new_id]
            report["photos"] += 1
            for c, *_ in boxes:
                report["kept"][keep[c]] += 1
            if dry_run:
                continue
            target_name = f"{name}_{image.stem}{image.suffix.lower()}"
            split = split or split_for(target_name, SHARES)
            shutil.copy2(image, out / "images" / split / target_name)
            lines = [f"{c} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}" for c, cx, cy, w, h in boxes]
            (out / "labels" / split / f"{Path(target_name).stem}.txt").write_text(
                "\n".join(lines) + ("\n" if lines else ""), encoding="utf-8"
            )
            photos[split] += 1
            for c, *_ in boxes:
                totals[split][keep[c]] += 1
        reports[name] = report

    summary = {
        "classes": keep,
        "sources": {
            n: {"photos": r["photos"], "duplicates_skipped": r["duplicates"], "unmapped_skipped": r["unmapped"], "empty_skipped": r["empty"], "kept": dict(r["kept"]), "dropped": dict(r["dropped"]), "label_map": r.get("map", {})}
            for n, r in reports.items()
        },
        "photos": dict(photos),
        "boxes": {s: dict(c) for s, c in totals.items()},
    }
    if not dry_run:
        (out / "data.yaml").write_text(
            "# Merged fastener dataset, built by training/build_merged.py — see split.json for sources and licences\n"
            f"path: {out.as_posix()}\ntrain: images/train\nval: images/val\ntest: images/test\nnames:\n"
            + "".join(f"  {i}: {n}\n" for i, n in enumerate(keep)),
            encoding="utf-8",
        )
        (out / "split.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=settings.PROJECT_ROOT / "datasets" / "fasteners_merged")
    parser.add_argument("--dry-run", action="store_true", help="Only report how each source's labels map")
    parser.add_argument("--classes", help=f"Comma-separated classes to keep (default all: {','.join(CLASSES)})")
    parser.add_argument("--skip", default="", help="Comma-separated source folders to leave out")
    args = parser.parse_args()
    for name in unpack_downloads():
        print(f"Unpacked downloads -> datasets/public/{name}/")
    keep = [c.strip() for c in args.classes.split(",") if c.strip()] if args.classes else None
    skip = {s.strip() for s in args.skip.split(",") if s.strip()}
    summary = build(args.out, args.dry_run, keep, skip)
    for name, s in summary["sources"].items():
        dup = f" · {s['duplicates_skipped']} duplicates skipped" if s["duplicates_skipped"] else ""
        if s["unmapped_skipped"]:
            dup += f" · {s['unmapped_skipped']} skipped for unmapped labels"
        if s["empty_skipped"]:
            dup += f" · {s['empty_skipped']} unlabelled skipped"
        print(f"{name}: {s['photos']} photos{dup} · kept {s['kept']}")
        print(f"    label map: {s['label_map']}")
        if s["dropped"]:
            print(f"    dropped: {s['dropped']}")
    if not args.dry_run:
        print(f"Written to {args.out}: photos {summary['photos']}")
        for split, boxes in summary["boxes"].items():
            print(f"  {split:5} {boxes}")


if __name__ == "__main__":
    main()
