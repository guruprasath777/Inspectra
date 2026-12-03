"""
List available webcams by probing indices 0-9 and reporting which ones open
successfully and at what resolution. Run this first to find the right
--camera index for capture_images.py.

Usage:
    python capture/list_cameras.py
"""

import cv2


def list_cameras(max_index: int = 10) -> None:
    print("Probing camera indices 0..%d ..." % (max_index - 1))
    found = []
    for index in range(max_index):
        cap = cv2.VideoCapture(index)
        if cap is not None and cap.isOpened():
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            print(f"  [{index}] OPENED  — reported resolution {width}x{height}")
            found.append(index)
        else:
            print(f"  [{index}] not available")
        cap.release()

    if not found:
        print("\nNo cameras found. Check OS permissions or that the webcam is "
              "connected and not in use by another app.")
    else:
        print(f"\nUsable camera indices: {found}")
        print("Pass one of these to capture_images.py with --camera <index>")


if __name__ == "__main__":
    list_cameras()
