"""
Region-of-interest (zone) cropping — Steps 4 & 13 of the plan.

Each zone is a rectangular pixel box (x, y, w, h) in the ALIGNED image's
coordinate space. Zones belong to a product and are defined in
config/products/<product>.json (loaded as config.catalog.Zone). Because the
part has a fixed orientation (§3), they are measured once on a reference image
and reused for every capture.
"""

from typing import TYPE_CHECKING

from config.catalog import Zone

if TYPE_CHECKING:  # numpy is only needed to *crop*, not to read zone definitions,
    import numpy as np  # so keep it out of import time — the web API reads zones
    # on a bare interpreter before the CV stack is installed.

__all__ = ["Zone", "crop_zone", "crop_all_zones"]


def crop_zone(image: "np.ndarray", zone: Zone) -> "np.ndarray":
    """Crop a single zone out of an aligned image, clamped to image bounds."""
    h_img, w_img = image.shape[:2]
    x0 = max(0, zone.x)
    y0 = max(0, zone.y)
    x1 = min(w_img, zone.x + zone.w)
    y1 = min(h_img, zone.y + zone.h)
    return image[y0:y1, x0:x1]


def crop_all_zones(image: "np.ndarray", zones: dict[str, Zone]) -> dict[str, "np.ndarray"]:
    """Crop every zone of a product out of an aligned image. Returns zone_id -> crop."""
    return {zone_id: crop_zone(image, zone) for zone_id, zone in zones.items()}
