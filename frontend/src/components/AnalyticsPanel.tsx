import type { Analytics, StreamStatus } from "../types";

interface StatCardProps {
  label: string;
  value: string | number;
  sublabel?: string;
  accent?: "green" | "blue" | "amber" | "red";
  icon?: string;
}

/** High-visibility metric card for the analytics row. */
export function StatCard({
  label,
  value,
  sublabel,
  accent = "green",
  icon,
}: StatCardProps) {
  return (
    <div className={`stat-card stat-card--${accent}`}>
      <div className="stat-card__header">
        {icon && <span className="stat-card__icon">{icon}</span>}
        <span className="stat-card__label">{label}</span>
      </div>
      <div className="stat-card__value">{value}</div>
      {sublabel && <div className="stat-card__sublabel">{sublabel}</div>}
    </div>
  );
}

interface AnalyticsPanelProps {
  analytics: Analytics;
  wsConnected: boolean;
}

/** Row of three stat cards: headcount, visitors, FPS/status. */
export function AnalyticsPanel({ analytics, wsConnected }: AnalyticsPanelProps) {
  const statusLabel = formatStatus(analytics.status, analytics.camera_connected);
  const statusAccent = statusAccentFor(analytics.status, analytics.camera_connected);

  return (
    <section className="analytics-panel">
      <StatCard
        label="Live Headcount"
        value={analytics.current_count}
        sublabel={
          analytics.active_track_ids.length > 0
            ? `IDs: ${analytics.active_track_ids.join(", ")}`
            : "No persons detected"
        }
        accent="green"
        icon="👤"
      />
      <StatCard
        label="Total Unique Visitors"
        value={analytics.cumulative_count}
        sublabel="Since session start"
        accent="blue"
        icon="📊"
      />
      <StatCard
        label="System FPS / Status"
        value={analytics.fps > 0 ? `${analytics.fps} FPS` : "—"}
        sublabel={`${statusLabel}${wsConnected ? "" : " · WS disconnected"}`}
        accent={statusAccent}
        icon="⚡"
      />
    </section>
  );
}

function formatStatus(status: StreamStatus, cameraConnected: boolean): string {
  if (status === "running" && !cameraConnected) return "Camera disconnected";
  const map: Record<StreamStatus, string> = {
    stopped: "Stopped",
    running: "Live",
    paused: "Paused",
    error: "Error",
  };
  return map[status] ?? status;
}

function statusAccentFor(
  status: StreamStatus,
  cameraConnected: boolean
): "green" | "blue" | "amber" | "red" {
  if (status === "error" || (status === "running" && !cameraConnected))
    return "red";
  if (status === "paused" || status === "stopped") return "amber";
  return "green";
}
