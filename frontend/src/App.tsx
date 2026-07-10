import { AnalyticsPanel } from "./components/AnalyticsPanel";
import { ControlPanel } from "./components/ControlPanel";
import { VideoViewport } from "./components/VideoViewport";
import { useStreamSocket } from "./hooks/useStreamSocket";
import "./App.css";

/**
 * Root dashboard layout:
 *   - Header with connection indicator
 *   - Analytics stat cards
 *   - Center video viewport (annotated live feed)
 *   - Side control panel (start/pause, reset, camera select)
 */
export default function App() {
  const { analytics, frameSrc, connected, sendCommand } = useStreamSocket();
  const isRunning = analytics.status === "running";

  return (
    <div className="app">
      <header className="app-header">
        <div className="app-header__brand">
          <span className="app-header__logo">◉</span>
          <div>
            <h1 className="app-header__title">People Counter</h1>
            <p className="app-header__subtitle">
              YOLO11 + ByteTrack · Real-time occupancy analytics
            </p>
          </div>
        </div>
        <div
          className={`app-header__connection ${connected ? "app-header__connection--ok" : ""}`}
        >
          <span className="app-header__connection-dot" />
          {connected ? "Connected" : "Reconnecting…"}
        </div>
      </header>

      <main className="app-main">
        <AnalyticsPanel analytics={analytics} wsConnected={connected} />

        <div className="app-content">
          <VideoViewport
            frameSrc={frameSrc}
            status={analytics.status}
            isRunning={isRunning}
          />
          <ControlPanel
            isRunning={isRunning}
            cameraIndex={analytics.camera_index}
            onCommand={sendCommand}
          />
        </div>
      </main>

      <footer className="app-footer">
        Fixed webcam · Person class (COCO 0) · Track IDs persist via ByteTrack
      </footer>
    </div>
  );
}
