"""
Training — Step 8 of the plan, part 2: fine-tune YOLO on one product's dataset.

    .venv\\Scripts\\python.exe training/build_dataset.py --product P02
    .venv\\Scripts\\python.exe training/train.py --product P02

Trains from small pretrained weights on the dataset that build_dataset.py made, then copies
the best weights to models/<product>.pt (e.g. models/p02.pt). The console picks that file up
for the product on its next inspection after a server restart, and the NOT inspected guard
stops firing once the model knows the product's parts.

Defaults suit the RTX 2050 laptop GPU (4 GB): the nano model, batch 8, 640 px. Small parts
such as screws may need a bigger image size (--imgsz 960) if they are missed; lower the batch
if CUDA runs out of memory.

The base weights are looked up locally first (models/, the project folder, the folder above
it). If none is found, Ultralytics downloads them — the script asks before it lets that
happen, unless --allow-download is given.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import settings  # noqa: E402
from config.catalog import get_product  # noqa: E402

DATASETS_DIR = settings.PROJECT_ROOT / "datasets"
RUNS_DIR = settings.PROJECT_ROOT / "runs"


def find_base_weights(name: str) -> Path | None:
    for folder in (settings.MODELS_DIR, settings.MODELS_DIR / "weights", settings.PROJECT_ROOT, settings.PROJECT_ROOT.parent):
        candidate = folder / name
        if candidate.is_file():
            return candidate
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--product", help="Product id, e.g. P02: trains models/<product>.pt from datasets/<product>/")
    parser.add_argument(
        "--dataset",
        help="Instead of a product: a folder in datasets/ (e.g. screws_public) — trains models/<name>.pt",
    )
    parser.add_argument("--name", help="Model name for --dataset (default: the dataset's name)")
    parser.add_argument("--base", default="yolov8n.pt", help="Pretrained weights to start from")
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--device", default=None, help="e.g. 0 for the GPU, cpu to force the CPU")
    parser.add_argument(
        "--workers",
        type=int,
        default=0 if sys.platform == "win32" else 4,
        help="Data-loader processes. 0 on Windows by default: each one loads PyTorch again, and several "
        "at once can exhaust the paging file (error 1455)",
    )
    parser.add_argument("--allow-download", action="store_true", help="Let Ultralytics download the base weights")
    args = parser.parse_args()

    if bool(args.product) == bool(args.dataset):
        parser.error("give either --product or --dataset")
    if args.product:
        product = get_product(args.product)
        dataset_dir = DATASETS_DIR / product.id.lower()
        run_name = product.id.lower()
        target = settings.product_model_path(product.id)
        what = f"{product.id} · {product.name}"
        hint = f"python training/build_dataset.py --product {product.id}"
    else:
        dataset_dir = DATASETS_DIR / args.dataset
        run_name = (args.name or args.dataset).lower()
        target = settings.MODELS_DIR / f"{run_name}.pt"
        what = f"the {args.dataset} dataset"
        hint = "python training/build_public.py"
    data_yaml = dataset_dir / "data.yaml"
    if not data_yaml.is_file():
        raise SystemExit(f"No dataset at {data_yaml}. Run: {hint}")

    base = find_base_weights(args.base)
    if base is None:
        if not args.allow_download:
            raise SystemExit(
                f"{args.base} is not in models/, the project folder or the folder above it. Put it there, "
                "or re-run with --allow-download to let Ultralytics download it."
            )
        base = Path(args.base)

    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise SystemExit("ultralytics isn't installed here. Use .venv\\Scripts\\python.exe (see README).") from exc

    print(f"Training {what} from {base} on {data_yaml}")
    model = YOLO(str(base))
    model.train(
        data=str(data_yaml),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        workers=args.workers,
        project=str(RUNS_DIR),
        name=run_name,
        exist_ok=True,
        # Phone photos come in any pose, so rotation and flips are fair augmentations.
        degrees=15.0,
        fliplr=0.5,
        flipud=0.2,
    )

    best = RUNS_DIR / run_name / "weights" / "best.pt"
    if not best.is_file():
        raise SystemExit(f"Training finished but {best} is missing — check the output above.")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best, target)
    print(f"Best weights copied to {target}. Restart api/server.py so the console loads them.")

    if (dataset_dir / "images" / "test").is_dir() and any((dataset_dir / "images" / "test").iterdir()):
        metrics = YOLO(str(target)).val(
            data=str(data_yaml), split="test", imgsz=args.imgsz, batch=args.batch, workers=args.workers
        )
        print(f"Held-out test set: mAP50 {metrics.box.map50:.3f} · precision {metrics.box.mp:.3f} · recall {metrics.box.mr:.3f}")


if __name__ == "__main__":
    main()
