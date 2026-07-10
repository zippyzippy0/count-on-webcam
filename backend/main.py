"""
FastAPI application — REST control endpoints and WebSocket streaming.

WebSocket protocol (JSON messages):
  Server → Client:
    { "type": "analytics", "data": { current_count, cumulative_count, fps, ... } }
    { "type": "frame",      "data": "<base64 JPEG>" }

  Client → Server:
    { "type": "start",  "camera_index": 0 }
    { "type": "pause" }
    { "type": "reset" }
    { "type": "set_camera", "camera_index": 1 }
"""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from config import CORS_ORIGINS
from tracker import PeopleCounter

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# Shared singleton — one counter instance for the whole application
counter = PeopleCounter()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Pre-load YOLO weights at startup; release camera on shutdown."""
    logger.info("Loading YOLO model…")
    counter.initialize()
    yield
    logger.info("Shutting down — releasing camera")
    counter.stop()


app = FastAPI(
    title="People Counter API",
    description="Real-time people counting with YOLO + ByteTrack",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# REST endpoints — lightweight control and status queries
# ---------------------------------------------------------------------------

@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/analytics")
async def get_analytics() -> dict[str, Any]:
    snap = counter.get_snapshot()
    return {
        "current_count": snap.current_count,
        "cumulative_count": snap.cumulative_count,
        "fps": snap.fps,
        "status": snap.status,
        "camera_index": snap.camera_index,
        "camera_connected": snap.camera_connected,
        "active_track_ids": snap.active_track_ids,
    }


@app.post("/api/start")
async def start_stream(camera_index: int = 0) -> dict[str, Any]:
    counter.start(camera_index=camera_index)
    return {"message": "Stream started", "status": counter.status}


@app.post("/api/pause")
async def pause_stream() -> dict[str, str]:
    counter.pause()
    return {"message": "Stream paused", "status": counter.status}


@app.post("/api/reset")
async def reset_counter() -> dict[str, Any]:
    counter.reset_cumulative()
    snap = counter.get_snapshot()
    return {
        "message": "Cumulative counter reset",
        "cumulative_count": snap.cumulative_count,
    }


@app.post("/api/camera/{index}")
async def set_camera(index: int) -> dict[str, Any]:
    counter.set_camera_index(index)
    return {"message": f"Camera switched to index {index}", "camera_index": index}


# ---------------------------------------------------------------------------
# WebSocket — real-time frame + analytics push (~30 fps target)
# ---------------------------------------------------------------------------

@app.websocket("/ws/stream")
async def websocket_stream(websocket: WebSocket) -> None:
    """
    Bidirectional WebSocket for live video and analytics.

    A background task listens for client control commands while the main
    loop pushes analytics + JPEG frames at ~30 fps.
    """
    await websocket.accept()
    logger.info("WebSocket client connected")

    async def receive_commands() -> None:
        try:
            while True:
                raw = await websocket.receive_text()
                msg = json.loads(raw)
                await _handle_ws_command(msg)
        except WebSocketDisconnect:
            pass
        except json.JSONDecodeError:
            logger.warning("Invalid JSON from client")

    receiver = asyncio.create_task(receive_commands())

    try:
        while True:
            snap = counter.get_snapshot()
            await websocket.send_json(
                {
                    "type": "analytics",
                    "data": {
                        "current_count": snap.current_count,
                        "cumulative_count": snap.cumulative_count,
                        "fps": snap.fps,
                        "status": snap.status,
                        "camera_index": snap.camera_index,
                        "camera_connected": snap.camera_connected,
                        "active_track_ids": snap.active_track_ids,
                    },
                }
            )

            frame_b64 = counter.get_latest_frame_b64()
            if frame_b64:
                await websocket.send_json(
                    {"type": "frame", "data": frame_b64}
                )

            await asyncio.sleep(1 / 30)

    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected")
    except Exception:
        logger.exception("WebSocket error")
    finally:
        receiver.cancel()


async def _handle_ws_command(msg: dict[str, Any]) -> None:
    """Dispatch control commands received over the WebSocket."""
    cmd = msg.get("type")

    if cmd == "start":
        camera_index = msg.get("camera_index", 0)
        counter.start(camera_index=camera_index)
    elif cmd == "pause":
        counter.pause()
    elif cmd == "reset":
        counter.reset_cumulative()
    elif cmd == "set_camera":
        index = msg.get("camera_index", 0)
        counter.set_camera_index(index)
    else:
        logger.warning("Unknown WebSocket command: %s", cmd)
