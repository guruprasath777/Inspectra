"""
Webcam capture tool for building the Inspectra dataset (Phase 2 / Step 6 of the
plan). Aims for ~100-200 images of the real part, ideally with slight
variation in position/lighting per the plan's dataset guidance.

Usage:
    python capture/capture_images.py --camera 0 --out data/images --label good

Controls while the preview window is focused:
    SPACE  -> save current frame
    q      -> quit

Saved files are named <label>_<counter>.jpg, e.g. good_0001.jpg, so you can
capture in multiple sessions/labels (e.g. "good", "missing_nut") without
overwriting earlier shots.
"""

import argparse
from pathlib import Path

import cv2


def next_counter(out_dir: Path, label: str) -> int:
    existing = list(out_dir.glob(f"{label}_*.jpg"))
    if not existing:
        return 1
    numbers = []
    for f in existing:
        try:
            numbers.append(int(f.stem.split("_")[-1]))
        except ValueError:
            continue
    return (max(numbers) + 1) if numbers else 1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", type=int, default=0, help="Camera index (see list_cameras.py)")
    parser.add_argument("--out", type=str, default="data/images", help="Output directory")
    parser.add_argument("--label", type=str, default="good", help="Filename prefix, e.g. 'good' or 'missing_nut'")
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    args = parser.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(args.camera)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, args.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, args.height)

    if not cap.isOpened():
        print(f"Could not open camera index {args.camera}. Try capture/list_cameras.py to find a valid index.")
        return

    counter = next_counter(out_dir, args.label)
    print("Camera opened. SPACE = save frame, q = quit.")

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                print("Failed to read frame from camera.")
                break

            display = frame.copy()
            cv2.putText(display, f"Next save: {args.label}_{counter:04d}.jpg  (SPACE=save, q=quit)",
                        (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            cv2.imshow("Inspectra capture", display)

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            elif key == ord(" "):
                filename = out_dir / f"{args.label}_{counter:04d}.jpg"
                cv2.imwrite(str(filename), frame)
                print(f"Saved {filename}")
                counter += 1
    finally:
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
