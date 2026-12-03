"""
Runtime capability detection — lets the API run in tiers.

The web UI must be usable before the full CV stack is installed, so every
heavy import is probed here once and the rest of the API degrades cleanly:

    Tier 0  stdlib only          -> config browsing + SIMULATED inspection
    Tier 1  + numpy, opencv      -> real images, ROI crops, webcam capture/stream
    Tier 2  + ultralytics (YOLO) -> real component detection

Nothing in this module imports the heavy packages at module scope, so
`python api/server.py` starts instantly on a bare interpreter.
"""

from __future__ import annotations

import importlib.util
from dataclasses import asdict, dataclass


def _installed(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


@dataclass(frozen=True)
class Capabilities:
    numpy: bool
    opencv: bool
    ultralytics: bool

    @property
    def tier(self) -> int:
        if self.numpy and self.opencv and self.ultralytics:
            return 2
        if self.numpy and self.opencv:
            return 1
        return 0

    @property
    def can_read_images(self) -> bool:
        return self.numpy and self.opencv

    @property
    def can_detect(self) -> bool:
        return self.can_read_images and self.ultralytics

    def missing(self) -> list[str]:
        return [name for name, present in asdict(self).items() if not present]

    def to_dict(self) -> dict:
        return {
            **asdict(self),
            "tier": self.tier,
            "can_read_images": self.can_read_images,
            "can_detect": self.can_detect,
            "missing": self.missing(),
        }


def detect() -> Capabilities:
    """Probe the environment. Cheap — safe to call per request."""
    return Capabilities(
        numpy=_installed("numpy"),
        opencv=_installed("cv2"),
        ultralytics=_installed("ultralytics"),
    )
