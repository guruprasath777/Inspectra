"""
Part alignment / perspective correction — Step 4 of the plan.

Because the part is always in a fixed orientation (per the plan's Section 3),
alignment can be as simple as "assume the camera + part position never
change" (no-op) up to full perspective correction if the camera or part can
shift slightly between shots.

This module currently ships a no-op aligner so the rest of the pipeline can
be built and tested end-to-end today. Extend `align_part()` once you have a
fixed camera rig and want to correct for small shifts.
"""

import numpy as np


def align_part(image: np.ndarray) -> np.ndarray:
    """
    Return an aligned version of `image` ready for ROI cropping.

    Current behavior: no-op passthrough. This is valid as long as your
    camera and part position are truly fixed (Section 3 of the plan).

    Extension point for later: if you find some shot-to-shot jitter, a
    common approach is:
      1. Detect a few fixed reference points on the part (e.g. corners,
         drilled reference holes, or ArUco/fiducial markers placed on the
         fixture).
      2. Compute a homography from the detected points to a canonical
         reference layout (cv2.findHomography).
      3. Warp the image into that canonical frame (cv2.warpPerspective).

    That would replace this function's body without changing its signature,
    so nothing downstream (roi.py) needs to change.
    """
    return image
