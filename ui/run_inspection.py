"""
CLI entry point — runs the full Inspectra pipeline on one image of one product:

    zones product:  image -> align -> crop zones -> detect per zone -> inspection engine -> report
    count product:  image -> detect over the whole frame -> count per part -> report

Usage:
    python ui/run_inspection.py --image data/images/good_0001.jpg
    python ui/run_inspection.py --image data/images/good_0001.jpg --product P01
    python ui/run_inspection.py --image data/images/p02_ref_0001.jpg --product P02

This proves the whole chain works end-to-end. Until YOLO is trained on the product's own
parts (training/train.py), detections use generic COCO classes and most parts will show
MISSING — that's expected, not a bug. Unlike the console, this tool runs anyway, so the
untrained baseline can be seen.
"""

import argparse
import sys
from pathlib import Path

# Make `python ui/run_inspection.py` work without setting PYTHONPATH.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cv2  # noqa: E402

from config import settings  # noqa: E402
from config.catalog import get_product  # noqa: E402
from detection.detector import ComponentDetector  # noqa: E402
from inspection.engine import run_count_inspection, run_inspection  # noqa: E402
from inspection.report import format_count_report, format_report  # noqa: E402
from pipeline.align import align_part  # noqa: E402
from pipeline.roi import crop_all_zones  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=str, required=True, help="Path to the captured image")
    parser.add_argument("--product", type=str, default=None, help="Product id from config/products/ (default: the first)")
    parser.add_argument("--confidence", type=float, default=settings.CONFIDENCE_THRESHOLD)
    args = parser.parse_args()

    product = get_product(args.product)
    image = cv2.imread(args.image)
    if image is None:
        print(f"Could not read image: {args.image}")
        return

    trained = settings.trained_model_for(product.id)
    detector = ComponentDetector(trained)
    print(f"Product: {product.name} ({product.id}, {product.mode} mode)")
    print(f"Using weights: {detector.weights_path}")

    match_on = product.match_on
    if match_on == "variant" and trained is None:
        match_on = "category"
        print("No trained model yet — checking parts by type only, so a wrong variant of the right type would pass.")

    if product.is_count:
        found = [(d.class_name, d.confidence) for d in detector.detect(image, confidence_threshold=args.confidence)]
        expected = {component_id: count.expected for component_id, count in product.counts.items()}
        result = run_count_inspection(found, expected, product.components, product.min_accept, match_on)
        print()
        print(format_count_report(result, product))
        return

    aligned = align_part(image)
    zone_crops = crop_all_zones(aligned, product.zones)

    zone_detections = {}
    for zone_id, crop in zone_crops.items():
        if crop.size == 0:
            print(f"Warning: zone {zone_id} crop is empty — check its box in {product.source_file}")
            zone_detections[zone_id] = (None, None)
            continue
        best = detector.best_detection(crop, confidence_threshold=args.confidence)
        if best is None:
            zone_detections[zone_id] = (None, None)
        else:
            zone_detections[zone_id] = (best.class_name, best.confidence)

    result = run_inspection(
        zone_detections, product.expected_assembly, product.components, product.min_accept, match_on
    )
    print()
    print(format_report(result, product))


if __name__ == "__main__":
    main()
