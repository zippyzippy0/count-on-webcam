interface VideoViewportProps {
  frameSrc: string;
  status: string;
  isRunning: boolean;
}

/**
 * Center-stage live video display.
 *
 * Renders base64 JPEG frames pushed over WebSocket. When no frame is
 * available a placeholder guides the user to start the stream.
 */
export function VideoViewport({ frameSrc, status, isRunning }: VideoViewportProps) {
  return (
    <section className="video-viewport">
      <div className="video-viewport__frame">
        {frameSrc ? (
          <img
            src={frameSrc}
            alt="Live annotated camera feed with YOLO bounding boxes"
            className="video-viewport__image"
          />
        ) : (
          <div className="video-viewport__placeholder">
            <div className="video-viewport__placeholder-icon">📷</div>
            <p className="video-viewport__placeholder-title">
              {isRunning ? "Waiting for camera frames…" : "Camera stream inactive"}
            </p>
            <p className="video-viewport__placeholder-hint">
              Press <strong>Start Stream</strong> to begin live people counting
            </p>
          </div>
        )}

        {isRunning && (
          <div className="video-viewport__badge">
            <span className="video-viewport__live-dot" />
            LIVE
          </div>
        )}
      </div>

      <p className="video-viewport__caption">
        YOLO detection + ByteTrack — person class only · Status: {status}
      </p>
    </section>
  );
}
