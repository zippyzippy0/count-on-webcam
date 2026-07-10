"""Application configuration for the people-counting service."""

from pathlib import Path

# Base paths
BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent

# YOLO model — yolo11n.pt preferred; falls back to yolov8n.pt if unavailable
MODEL_NAME = "yolo11n.pt"
MODEL_FALLBACK = "yolov8n.pt"

# COCO class ID for "person"
PERSON_CLASS_ID = 0

# ByteTrack tracker config shipped with Ultralytics
TRACKER_CONFIG = "bytetrack.yaml"

# Camera indices to try when opening a webcam
CAMERA_INDICES = [0, 1, 2]

# JPEG quality for frames streamed to the browser (0–100)
STREAM_JPEG_QUALITY = 75

# Target inference resolution (width) — smaller = faster on CPU
INFERENCE_IMGSZ = 640

# CORS origins allowed for the React dev server and production builds
CORS_ORIGINS = [
    "http://localhost:5173",
    "http://localhost:3000",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:3000",
]
