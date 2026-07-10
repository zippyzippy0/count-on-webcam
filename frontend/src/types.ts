/** Analytics metrics streamed from the backend over WebSocket. */
export interface Analytics {
  current_count: number;
  cumulative_count: number;
  fps: number;
  status: StreamStatus;
  camera_index: number;
  camera_connected: boolean;
  active_track_ids: number[];
}

export type StreamStatus = "stopped" | "running" | "paused" | "error";

/** Outbound WebSocket control commands sent to the backend. */
export type WsCommand =
  | { type: "start"; camera_index?: number }
  | { type: "pause" }
  | { type: "reset" }
  | { type: "set_camera"; camera_index: number };

/** Inbound WebSocket message envelope from the server. */
export type WsMessage =
  | { type: "analytics"; data: Analytics }
  | { type: "frame"; data: string };
