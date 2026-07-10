"""
YOLO + ByteTrack people counting engine.

Processing pipeline per frame:
  1. Grab raw BGR frame from CameraStream
  2. Run model.track() with persist=True and bytetrack.yaml
  3. Filter detections to person class (COCO id 0)
  4. Update current count (unique track IDs in this frame)
  5. Update cumulative count (all unique IDs seen since session start)
  6. Annotate frame with bounding boxes and track IDs
  7. Encode annotated frame as JPEG for WebSocket transport
"""

from __future__ import annotations

import base64
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Optional, Set

import cv2
import numpy as np
from ultralytics import YOLO

from camera import CameraStream
from config import (
    INFERENCE_IMGSZ,
    MODEL_FALLBACK,
    MODEL_NAME,
    PERSON_CLASS_ID,
    STREAM_JPEG_QUALITY,
    TRACKER_CONFIG,
)

logger = logging.getLogger(__name__)


@dataclass
class AnalyticsSnapshot:
    """Point-in-time metrics broadcast to connected WebSocket clients."""

    current_count: int = 0
    cumulative_count: int = 0
    fps: float = 0.0
    status: str = "stopped"  # stopped | running | paused | error
    camera_index: int = 0
    camera_connected: bool = False
    active_track_ids: list[int] = field(default_factory=list)


class PeopleCounter:
    """
    Orchestrates camera capture, YOLO inference, ByteTrack tracking, and metrics.

    Two distinct counters are maintained:
      - current_count: number of unique track IDs visible in the latest frame
      - cumulative_count: total unique track IDs observed since last reset
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._model: Optional[YOLO] = None
        self._camera = CameraStream(camera_index=0)

        self._running = False
        self._paused = False
        self._processing_thread: Optional[threading.Thread] = None

        # Metrics
        self._current_count = 0
        self._cumulative_count = 0
        self._seen_track_ids: Set[int] = set()
        self._active_track_ids: list[int] = []
        self._fps = 0.0
        self._status = "stopped"

        # Latest annotated frame encoded as base64 JPEG for the frontend
        self._latest_frame_b64: str = ""

        # FPS calculation
        self._frame_times: list[float] = []
        self._fps_window = 30

    def _load_model(self) -> YOLO:
        """Load YOLO weights, falling back to yolov8n if yolo11n is unavailable."""
        try:
            model = YOLO(MODEL_NAME)
            logger.info("Loaded model: %s", MODEL_NAME)
            return model
        except Exception:
            logger.warning(
                "%s not found — falling back to %s", MODEL_NAME, MODEL_FALLBACK
            )
            model = YOLO(MODEL_FALLBACK)
            logger.info("Loaded fallback model: %s", MODEL_FALLBACK)
            return model

    def initialize(self) -> None:
        """Eagerly load the YOLO model (call once at startup)."""
        if self._model is None:
            self._model = self._load_model()

    @property
    def status(self) -> str:
        return self._status

    def get_snapshot(self) -> AnalyticsSnapshot:
        """Thread-safe read of current analytics for API / WebSocket broadcast."""
        with self._lock:
            return AnalyticsSnapshot(
                current_count=self._current_count,
                cumulative_count=self._cumulative_count,
                fps=round(self._fps, 1),
                status=self._status,
                camera_index=self._camera.camera_index,
                camera_connected=self._camera.is_connected,
                active_track_ids=list(self._active_track_ids),
            )

    def get_latest_frame_b64(self) -> str:
        """Return the most recent annotated JPEG frame as a base64 string."""
        with self._lock:
            return self._latest_frame_b64

    def start(self, camera_index: Optional[int] = None) -> None:
        """
        Start (or resume) the processing loop.

        Opens the webcam, spawns the inference thread, and begins streaming.
        """
        if camera_index is not None:
            self._camera.switch_camera(camera_index)
        elif not self._camera.is_connected:
            self._camera.start()

        self.initialize()
        self._paused = False
        self._running = True
        self._status = "running"

        if self._processing_thread is None or not self._processing_thread.is_alive():
            self._processing_thread = threading.Thread(
                target=self._process_loop,
                daemon=True,
                name="yolo-track-loop",
            )
            self._processing_thread.start()

        logger.info("People counter started")

    def pause(self) -> None:
        """Pause inference and release the camera to free hardware."""
        self._paused = True
        self._running = False
        self._status = "paused"
        self._camera.stop()
        logger.info("People counter paused — camera released")

    def stop(self) -> None:
        """Fully stop processing and release all resources."""
        self._running = False
        self._paused = False
        self._status = "stopped"
        self._camera.stop()

        if self._processing_thread is not None:
            self._processing_thread.join(timeout=3.0)
            self._processing_thread = None

        logger.info("People counter stopped")

    def reset_cumulative(self) -> None:
        """Reset the cumulative unique-visitor counter to zero."""
        with self._lock:
            self._cumulative_count = 0
            self._seen_track_ids.clear()
        logger.info("Cumulative counter reset")

    def set_camera_index(self, index: int) -> None:
        """Hot-swap to a different webcam index, or store preference when stopped."""
        was_running = self._running and not self._paused
        if was_running:
            self._camera.stop()
            self._camera.switch_camera(index)
            self._status = "running"
        else:
            self._camera.set_index(index)
        logger.info("Camera index set to %d", index)

    def _update_fps(self) -> None:
        """Rolling-window FPS based on wall-clock time between processed frames."""
        now = time.perf_counter()
        self._frame_times.append(now)
        if len(self._frame_times) > self._fps_window:
            self._frame_times.pop(0)
        if len(self._frame_times) >= 2:
            elapsed = self._frame_times[-1] - self._frame_times[0]
            if elapsed > 0:
                self._fps = (len(self._frame_times) - 1) / elapsed

    def _annotate_frame(
        self, frame: np.ndarray, results: Any
    ) -> tuple[np.ndarray, list[int]]:
        """
        Draw bounding boxes and track IDs on the frame.

        Only person-class detections with a valid track ID are annotated.
        Returns the annotated frame and the list of active track IDs.
        """
        annotated = frame.copy()
        active_ids: list[int] = []

        if results is None or len(results) == 0:
            return annotated, active_ids

        result = results[0]
        if result.boxes is None:
            return annotated, active_ids

        boxes = result.boxes
        for i in range(len(boxes)):
            cls_id = int(boxes.cls[i])
            if cls_id != PERSON_CLASS_ID:
                continue

            track_id = int(boxes.id[i]) if boxes.id is not None else None
            if track_id is None:
                continue

            active_ids.append(track_id)

            x1, y1, x2, y2 = map(int, boxes.xyxy[i])
            conf = float(boxes.conf[i])

            # Bounding box — green for tracked persons
            cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 220, 80), 2)

            label = f"ID:{track_id} {conf:.0%}"
            (tw, th), baseline = cv2.getTextSize(
                label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2
            )
            cv2.rectangle(
                annotated,
                (x1, y1 - th - baseline - 6),
                (x1 + tw + 4, y1),
                (0, 220, 80),
                -1,
            )
            cv2.putText(
                annotated,
                label,
                (x1 + 2, y1 - baseline - 4),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (0, 0, 0),
                2,
            )

        # Overlay summary text on the frame
        summary = f"Live: {len(active_ids)}  |  Total: {self._cumulative_count}"
        cv2.putText(
            annotated,
            summary,
            (12, 32),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (255, 255, 255),
            3,
        )
        cv2.putText(
            annotated,
            summary,
            (12, 32),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (0, 220, 80),
            2,
        )

        return annotated, active_ids

    def _encode_frame(self, frame: np.ndarray) -> str:
        """Encode a BGR numpy array to a base64 JPEG string for WebSocket transport."""
        ok, buffer = cv2.imencode(
            ".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, STREAM_JPEG_QUALITY]
        )
        if not ok:
            return ""
        return base64.b64encode(buffer).decode("utf-8")

    def _process_loop(self) -> None:
        """
        Main inference loop — runs on a dedicated background thread.

        Each iteration:
          1. Reads the latest frame from the camera buffer
          2. Runs YOLO track() with ByteTrack persistence
          3. Filters to person class and extracts track IDs
          4. Updates current / cumulative counters
          5. Annotates and JPEG-encodes the frame for the client
        """
        logger.info("Processing loop started")

        while self._running:
            if self._paused:
                time.sleep(0.1)
                continue

            # Step 1 — grab the freshest frame from the camera thread
            frame = self._camera.read()
            if frame is None:
                time.sleep(0.02)
                continue

            try:
                # Step 2 — YOLO detection + ByteTrack association
                # persist=True keeps track IDs consistent across frames
                results = self._model.track(
                    frame,
                    persist=True,
                    tracker=TRACKER_CONFIG,
                    classes=[PERSON_CLASS_ID],
                    imgsz=INFERENCE_IMGSZ,
                    verbose=False,
                )

                # Step 3 — draw annotations and collect active track IDs
                annotated, active_ids = self._annotate_frame(frame, results)

                # Step 4 — update metrics
                with self._lock:
                    self._active_track_ids = active_ids
                    self._current_count = len(active_ids)

                    for tid in active_ids:
                        if tid not in self._seen_track_ids:
                            self._seen_track_ids.add(tid)
                            self._cumulative_count += 1

                    self._update_fps()

                    # Step 5 — encode for WebSocket delivery
                    self._latest_frame_b64 = self._encode_frame(annotated)

                if not self._camera.is_connected:
                    self._status = "error"

            except Exception:
                logger.exception("Error in processing loop")
                self._status = "error"
                time.sleep(0.5)

        logger.info("Processing loop exited")
