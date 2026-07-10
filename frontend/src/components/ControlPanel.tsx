import type { WsCommand } from "../types";

interface ControlPanelProps {
  isRunning: boolean;
  cameraIndex: number;
  onCommand: (cmd: WsCommand) => void;
}

const CAMERA_OPTIONS = [0, 1, 2];

/**
 * Interactive control panel for stream lifecycle and camera selection.
 *
 * Commands are sent over the existing WebSocket to avoid REST latency.
 */
export function ControlPanel({
  isRunning,
  cameraIndex,
  onCommand,
}: ControlPanelProps) {
  const handleStartPause = () => {
    if (isRunning) {
      onCommand({ type: "pause" });
    } else {
      onCommand({ type: "start", camera_index: cameraIndex });
    }
  };

  const handleReset = () => {
    if (window.confirm("Reset the cumulative visitor counter to zero?")) {
      onCommand({ type: "reset" });
    }
  };

  const handleCameraChange = (index: number) => {
    onCommand({ type: "set_camera", camera_index: index });
  };

  return (
    <section className="control-panel">
      <h2 className="control-panel__title">Controls</h2>

      <div className="control-panel__actions">
        <button
          type="button"
          className={`btn ${isRunning ? "btn--warning" : "btn--primary"}`}
          onClick={handleStartPause}
        >
          {isRunning ? "⏸ Pause Stream" : "▶ Start Stream"}
        </button>

        <button
          type="button"
          className="btn btn--secondary"
          onClick={handleReset}
        >
          ↺ Reset Counter
        </button>
      </div>

      <div className="control-panel__field">
        <label htmlFor="camera-select" className="control-panel__label">
          Camera Index
        </label>
        <select
          id="camera-select"
          className="control-panel__select"
          value={cameraIndex}
          onChange={(e) => handleCameraChange(Number(e.target.value))}
        >
          {CAMERA_OPTIONS.map((idx) => (
            <option key={idx} value={idx}>
              Camera {idx}
            </option>
          ))}
        </select>
        <p className="control-panel__hint">
          Tries indices 0 → 1 → 2 with DirectShow fallback on Windows
        </p>
      </div>
    </section>
  );
}
