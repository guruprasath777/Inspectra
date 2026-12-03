"""
Tests for training-photo names (api/server.py, next_numbered): p02_0001.jpg, p02_0002.jpg …

Run with:
    python tests/test_training_capture.py
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api.server import next_numbered, numbered_photos  # noqa: E402


def test_numbering_starts_at_one_and_continues_after_the_highest():
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        assert next_numbered(folder, "p02").name == "p02_0001.jpg"
        for name in ("p02_0001.jpg", "p02_0007.jpg", "p02_ref_0001.jpg", "p01_0099.jpg", "p02_0003.png"):
            (folder / name).write_bytes(b"x")
        assert next_numbered(folder, "p02").name == "p02_0008.jpg"
        assert sorted(p.name for p in numbered_photos(folder, "p02")) == ["p02_0001.jpg", "p02_0007.jpg"]
