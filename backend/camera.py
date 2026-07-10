"""
Webcam capture with robust initialization and safe resource release.

Frames are grabbed in a dedicated thread-safe loop. On Windows we prefer
cv2.CAP_DSHOW because the default MSMF backend often fails on USB webcams.
"""

from __future__ import annotations

import logging
import platform
import threading
import time
from typing import Generator, Optional

import cv2
import numpy as np

from config import CAMERA_INDICES

logger = logging.getLogger(__name__)


def _open_capture(camera_index: int) -> Optional[cv2.VideoCapture]:
    """
    Attempt to open a camera at `camera_index` using platform-specific backends.

    Tries CAP_DSHOW first on Windows, then falls back to the default backend.
    Returns an opened VideoCapture or None if every attempt fails.
    """
    backends: list[tuple[str, int]] = []

    if platform.system() == "Windows":
        # DirectShow is the most reliable backend for USB webcams on Windows.
        backends.append(("CAP_DSHOW", cv2.CAP_DSHOW))

    # Default backend — works on Linux (V4L2) and macOS (AVFoundation).
    backends.append(("default", cv2.CAP_ANY))

    for label, backend_id in backends:
        cap = cv2.VideoCapture(camera_index, backend_id)
        if cap.isOpened():
            # Warm-up read — some drivers return black frames until the first grab.
            ret, _ = cap.read()
            if ret:
                logger.info(
                    "Camera %d opened via %s backend", camera_index, label
                )
                return cap
            cap.release()
            logger.warning(
                "Camera %d opened with %s but first frame read failed",
                camera_index,
                label,
            )
        else:
            cap.release()

    return None


def open_camera(preferred_index: int = 0) -> cv2.VideoCapture:
    """
    Open a webcam, trying `preferred_index` first then remaining indices.

    Raises RuntimeError if no camera can be opened across all indices/backends.
    """
    indices = [preferred_index] + [
        i for i in CAMERA_INDICES if i != preferred_index
    ]

    for index in indices:
        cap = _open_capture(index)
        if cap is not None:
            # Request a reasonable capture resolution; drivers may ignore this.
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
            cap.set(cv2.CAP_PROP_FPS, 30)
            return cap

        logger.warning("Could not open camera index %d", index)

    raise RuntimeError(
        f"Failed to open any camera. Tried indices: {indices}. "
        "Check that a webcam is connected and not in use by another app."
    )


class CameraStream:
    """
    Thread-safe wrapper around cv2.VideoCapture.

    A background thread continuously grabs frames into a shared buffer so the
    main processing loop never blocks on slow camera I/O.
    """

    def __init__(self, camera_index: int = 0) -> None:
        self._camera_index = camera_index
        self._cap: Optional[cv2.VideoCapture] = None
        self._frame: Optional[np.ndarray] = None
        self._lock = threading.Lock()
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._last_grab_time = 0.0
        self._connected = False

    @property
    def camera_index(self) -> int:
        return self._camera_index

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def last_grab_time(self) -> float:
        return self._last_grab_time

    def start(self) -> None:
        """Open the camera and begin the background grab loop."""
        self.stop()
        self._cap = open_camera(self._camera_index)
        self._running = True
        self._connected = True
        self._thread = threading.Thread(
            target=self._grab_loop, daemon=True, name="camera-grab"
        )
        self._thread.start()
        logger.info("Camera stream started on index %d", self._camera_index)

    def stop(self) -> None:
        """
        Signal the grab loop to exit and release all hardware resources.

        Must be called when pausing or shutting down to avoid locking the camera.
        """
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

        if self._cap is not None:
            self._cap.release()
            self._cap = None
            logger.info("Camera hardware released")

        with self._lock:
            self._frame = None

        self._connected = False

    def switch_camera(self, new_index: int) -> None:
        """Stop the current stream and reopen on a different camera index."""
        self._camera_index = new_index
        self.start()

    def set_index(self, new_index: int) -> None:
        """Update the preferred camera index without opening hardware."""
        self._camera_index = new_index

    def _grab_loop(self) -> None:
        """
        Continuously read frames from the VideoCapture into the shared buffer.

        If consecutive reads fail the stream is marked disconnected so the UI
        can surface a camera health warning.
        """
        consecutive_failures = 0
        max_failures = 30

        while self._running and self._cap is not None:
            ret, frame = self._cap.read()
            if ret and frame is not None:
                with self._lock:
                    self._frame = frame
                self._last_grab_time = time.time()
                self._connected = True
                consecutive_failures = 0
            else:
                consecutive_failures += 1
                if consecutive_failures >= max_failures:
                    logger.error("Camera read failed %d times — marking disconnected", max_failures)
                    self._connected = False
                    break
                time.sleep(0.01)

    def read(self) -> Optional[np.ndarray]:
        """Return the most recent frame (a copy) or None if unavailable."""
        with self._lock:
            if self._frame is None:
                return None
            return self._frame.copy()

    def __enter__(self) -> "CameraStream":
        self.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.stop()
