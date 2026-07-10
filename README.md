# People Counter — Real-Time Webcam Analytics

Production-ready web application for **real-time people counting and tracking** using a fixed webcam. Built with **YOLO11** (Ultralytics) + **ByteTrack**, a **FastAPI** backend, and a **React / TypeScript** dashboard.

## Architecture

```
┌─────────────────┐     WebSocket (~30 fps)      ┌──────────────────────────┐
│  React Dashboard │ ◄──────────────────────────► │  FastAPI Backend         │
│  (TypeScript)    │   analytics + JPEG frames    │                          │
└─────────────────┘                              │  ┌────────────────────┐  │
                                                 │  │ CameraStream       │  │
                                                 │  │ (threaded grab)    │  │
                                                 │  └─────────┬──────────┘  │
                                                 │            ▼             │
                                                 │  ┌────────────────────┐  │
                                                 │  │ YOLO + ByteTrack   │  │
                                                 │  │ model.track()      │  │
                                                 │  └─────────┬──────────┘  │
                                                 │            ▼             │
                                                 │  Metrics: current +    │
                                                 │  cumulative track IDs  │
                                                 └──────────────────────────┘
```

### Processing pipeline (per frame)

1. **Grab** — background thread reads the latest BGR frame from the webcam
2. **Detect** — YOLO11n inference restricted to person class (COCO id `0`)
3. **Track** — ByteTrack assigns persistent IDs via `model.track(persist=True, tracker="bytetrack.yaml")`
4. **Count** — update live headcount (IDs in frame) and cumulative visitors (all unique IDs since reset)
5. **Annotate** — draw bounding boxes + track IDs on the frame
6. **Serve** — JPEG-encode and push over WebSocket to the browser

### Metrics

| Metric | Description |
|--------|-------------|
| **Live Headcount** | Unique track IDs present in the current frame |
| **Total Unique Visitors** | All unique track IDs seen since session start (or last reset) |
| **FPS / Status** | Inference throughput and camera connection health |

## Prerequisites

- **Python 3.10+**
- **Node.js 18+**
- A USB webcam (or built-in camera)
- Optional: NVIDIA GPU with CUDA for higher FPS

## Quick Start

### 1. Backend

```bash
cd backend
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

On first run, Ultralytics automatically downloads `yolo11n.pt` (or falls back to `yolov8n.pt`).

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173** in your browser.

### 3. Use the dashboard

1. Click **Start Stream** to open the webcam and begin tracking
2. Watch the live annotated feed with bounding boxes and track IDs
3. Use **Pause Stream** to release the camera hardware
4. Use **Reset Counter** to zero the cumulative visitor count
5. Select **Camera 0 / 1 / 2** from the dropdown to switch devices

## API Reference

### REST

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/health` | Health check |
| `GET` | `/api/analytics` | Current metrics snapshot |
| `POST` | `/api/start?camera_index=0` | Start stream |
| `POST` | `/api/pause` | Pause and release camera |
| `POST` | `/api/reset` | Reset cumulative counter |
| `POST` | `/api/camera/{index}` | Switch camera index |

### WebSocket — `ws://localhost:8000/ws/stream`

**Server → Client:**

```json
{ "type": "analytics", "data": { "current_count": 2, "cumulative_count": 15, "fps": 24.5, "status": "running", ... } }
{ "type": "frame", "data": "<base64 JPEG>" }
```

**Client → Server:**

```json
{ "type": "start", "camera_index": 0 }
{ "type": "pause" }
{ "type": "reset" }
{ "type": "set_camera", "camera_index": 1 }
```

## Camera fallback (Windows)

If the default backend fails, the app automatically:

1. Tries camera indices **0 → 1 → 2**
2. On Windows, prefers **`cv2.CAP_DSHOW`** (DirectShow) before the default backend
3. Marks the stream as **error** if 30 consecutive frame reads fail

## Project structure

```
COUNT/
├── backend/
│   ├── main.py           # FastAPI app, REST + WebSocket
│   ├── tracker.py        # YOLO + ByteTrack processing loop
│   ├── camera.py         # Webcam capture with fallback logic
│   ├── config.py         # Model, tracker, and stream settings
│   ├── bytetrack.yaml    # ByteTrack tracker configuration
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.tsx
│   │   ├── components/   # VideoViewport, AnalyticsPanel, ControlPanel
│   │   └── hooks/        # useStreamSocket
│   └── package.json
└── README.md
```

## Configuration

Edit `backend/config.py`:

| Setting | Default | Purpose |
|---------|---------|---------|
| `MODEL_NAME` | `yolo11n.pt` | Primary YOLO weights |
| `INFERENCE_IMGSZ` | `640` | Inference resolution |
| `STREAM_JPEG_QUALITY` | `75` | WebSocket frame quality |
| `CAMERA_INDICES` | `[0, 1, 2]` | Fallback camera indices |

## Production notes

- Run backend with `uvicorn main:app --host 0.0.0.0 --port 8000` (no `--reload`)
- Build frontend: `cd frontend && npm run build` — serve `dist/` behind nginx
- Set `VITE_WS_URL=wss://your-domain/ws/stream` for production WebSocket URL
- Use a GPU build of PyTorch for significantly higher FPS

## License

Ultralytics YOLO is licensed under [AGPL-3.0](https://ultralytics.com/license). Ensure compliance for commercial deployments.
