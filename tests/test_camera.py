"""
Tests for api/camera.py — switching cameras mustn't let the old stream close the new one.
No webcam or OpenCV needed: the handles are stand-ins.

Run with:
    python tests/test_camera.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api.camera import CameraManager  # noqa: E402


class _Handle:
    def __init__(self):
        self.closed = False

    def release(self):
        self.closed = True


def test_old_stream_ending_does_not_close_the_new_camera():
    manager = CameraManager()
    old, new = _Handle(), _Handle()
    # The live view switched from camera 0 to camera 1: acquire() closed `old`, opened `new`.
    manager._cap, manager._index, manager._refcount = new, 1, 1

    manager.release(old)  # the camera-0 stream notices its handle is gone and ends
    assert manager._cap is new and not new.closed
    assert manager._refcount == 1

    manager.release(new)  # the camera-1 stream ends
    assert new.closed and manager._cap is None


def test_release_without_a_handle_still_counts_down():
    manager = CameraManager()
    handle = _Handle()
    manager._cap, manager._refcount = handle, 2
    manager.release()
    assert manager._refcount == 1 and not handle.closed
    manager.release()
    assert handle.closed
