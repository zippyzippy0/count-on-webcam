import { useCallback, useEffect, useRef, useState } from "react";
import type { Analytics, WsCommand, WsMessage } from "../types";

const WS_URL =
  import.meta.env.VITE_WS_URL ??
  `${window.location.protocol === "https:" ? "wss" : "ws"}://${window.location.hostname}:8000/ws/stream`;

const DEFAULT_ANALYTICS: Analytics = {
  current_count: 0,
  cumulative_count: 0,
  fps: 0,
  status: "stopped",
  camera_index: 0,
  camera_connected: false,
  active_track_ids: [],
};

/**
 * Manages the WebSocket connection to the backend streaming endpoint.
 *
 * Receives two message types:
 *   - "analytics" — live headcount, cumulative visitors, FPS, camera health
 *   - "frame"     — base64 JPEG of the annotated video feed
 *
 * Sends control commands (start / pause / reset / set_camera) over the same socket.
 */
export function useStreamSocket() {
  const [analytics, setAnalytics] = useState<Analytics>(DEFAULT_ANALYTICS);
  const [frameSrc, setFrameSrc] = useState<string>("");
  const [connected, setConnected] = useState(false);

  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimer = useRef<ReturnType<typeof setTimeout>>();

  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return;

    const ws = new WebSocket(WS_URL);
    wsRef.current = ws;

    ws.onopen = () => setConnected(true);

    ws.onclose = () => {
      setConnected(false);
      reconnectTimer.current = setTimeout(connect, 2000);
    };

    ws.onerror = () => ws.close();

    ws.onmessage = (event) => {
      const msg: WsMessage = JSON.parse(event.data);

      if (msg.type === "analytics") {
        setAnalytics(msg.data);
      } else if (msg.type === "frame") {
        // data:image/jpeg URL for immediate <img> rendering without blob overhead
        setFrameSrc(`data:image/jpeg;base64,${msg.data}`);
      }
    };
  }, []);

  useEffect(() => {
    connect();
    return () => {
      clearTimeout(reconnectTimer.current);
      wsRef.current?.close();
    };
  }, [connect]);

  const sendCommand = useCallback((cmd: WsCommand) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(cmd));
    }
  }, []);

  return { analytics, frameSrc, connected, sendCommand };
}
