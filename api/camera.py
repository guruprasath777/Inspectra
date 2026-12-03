"""
Webcam access for the live view (Tier 1+).

Refcounted so the MJPEG stream and a one-off capture can share a single
open device — Windows in particular gets unhappy when two handles are
opened on the same camera index.
"""

from __future__ import annotations

import threading

from config import settings


class CameraError(RuntimeError):
    pass


class CameraManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        # One frame read at a time: the live view and a capture or identify can share a camera.
        self._read_lock = threading.Lock()
        self._cap = None
        self._refcount = 0
        self._index = settings.DEFAULT_CAMERA_INDEX

    @property
    def index(self) -> int:
        return self._index

    def acquire(self, index: int | None = None):
        """Open the device (or reuse the open one) and bump the refcount."""
        import cv2  # Tier 1

        with self._lock:
            wanted = self._index if index is None else index
            if self._cap is not None and wanted != self._index:
                self._cap.release()
                self._cap = None
                self._refcount = 0

            self._index = wanted
            if self._cap is None:
                # CAP_DSHOW avoids the multi-second MSMF open delay on Windows.
                backend = getattr(cv2, "CAP_DSHOW", 0)
                cap = cv2.VideoCapture(self._index, backend) if backend else cv2.VideoCapture(self._index)
                if not cap.isOpened():
                    cap.release()
                    raise CameraError(
                        f"Could not open camera index {self._index}. "
                        "Run capture/list_cameras.py to find the right index."
                    )
                width, height = settings.CAPTURE_RESOLUTION
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
                self._cap = cap

            self._refcount += 1
            return self._cap

    def release(self, cap=None) -> None:
        """
        Drop one reference. Pass the handle acquire() returned: after a switch to another
        camera the old handle is already closed, and its stream ending must not close the new one.
        """
        with self._lock:
            if cap is not None and cap is not self._cap:
                return
            self._refcount = max(0, self._refcount - 1)
            if self._refcount == 0 and self._cap is not None:
                self._cap.release()
                self._cap = None

    def grab(self, index: int | None = None):
        """Read a single frame. Returns a BGR array."""
        cap = self.acquire(index)
        try:
            ok, frame = self.read(cap)
            if not ok or frame is None:
                raise CameraError("Camera opened but returned no frame.")
            return frame
        finally:
            self.release(cap)

    def read(self, cap):
        """cap.read(), one caller at a time, so two readers of the same camera don't collide."""
        with self._read_lock:
            return cap.read()

    def is_open(self) -> bool:
        return self._cap is not None

    def list_cameras(self, max_index: int = 6) -> list[dict]:
        """
        Every camera index that opens, with its resolution. The one already open for the live
        view is reported as it is rather than opened a second time, which Windows dislikes.
        OpenCV can't read device names, so cameras are known by index.
        """
        import cv2  # Tier 1

        backend = getattr(cv2, "CAP_DSHOW", 0)
        found = []
        # Hold the lock for the whole scan: a stream opening a camera while the scan has it open
        # would fail, since Windows allows one handle per camera. The stream waits instead.
        with self._lock:
            for index in range(max_index):
                if self._cap is not None and index == self._index:
                    width = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                    height = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                    found.append({"index": index, "width": width, "height": height, "in_use": True})
                    continue
                cap = cv2.VideoCapture(index, backend) if backend else cv2.VideoCapture(index)
                try:
                    if cap.isOpened():
                        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                        found.append({"index": index, "width": width, "height": height, "in_use": False})
                finally:
                    cap.release()
        return found


manager = CameraManager()
