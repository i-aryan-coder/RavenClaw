import { AlertTriangle, Camera, Film, RadioTower } from "lucide-react";

import { type VideoSource } from "../api/videoSources";

interface LiveFeedGridProps {
  sources: VideoSource[];
  onStart: (sourceId: string) => Promise<void>;
  onStop: (sourceId: string) => Promise<void>;
}

const MAX_GRID_SOURCES = 5;

function formatDuration(seconds: number | null): string {
  if (seconds === null) {
    return "Unknown";
  }

  const minutes = Math.floor(seconds / 60);
  const remainingSeconds = Math.round(seconds % 60);

  if (minutes === 0) {
    return `${remainingSeconds}s`;
  }

  return `${minutes}m ${remainingSeconds}s`;
}

function formatResolution(source: VideoSource): string {
  if (source.width === null || source.height === null) {
    return "Resolution pending";
  }

  return `${source.width}×${source.height}`;
}

function getFeedState(source: VideoSource): { label: string; detail: string; tone: string } {
  if (source.last_error) {
    return {
      label: "Degraded",
      detail: source.last_error,
      tone: "error",
    };
  }

  if (source.extracted_frame_count > 0) {
    return {
      label: "Metadata ready",
      detail: `${source.extracted_frame_count} extracted from ${source.frame_count} total frames.`,
      tone: "ready",
    };
  }

  if (source.status === "running") {
    return {
      label: "Stream warming up",
      detail: "Source is running, but the latest-frame endpoint is not available yet.",
      tone: "pending",
    };
  }

  return {
    label: "Awaiting latest frame endpoint",
    detail: "Use source controls and processing jobs to prepare evidence for analyst review.",
    tone: "empty",
  };
}

function selectFeedSources(sources: VideoSource[]): VideoSource[] {
  const streamSources = sources.filter(
    (source) => source.source_type === "rtsp" || source.source_type === "webrtc",
  );

  return (streamSources.length > 0 ? streamSources : sources).slice(0, MAX_GRID_SOURCES);
}

export function LiveFeedGrid({ sources, onStart, onStop }: LiveFeedGridProps) {
  const visibleSources = selectFeedSources(sources);
  const hasStreamSources = sources.some(
    (source) => source.source_type === "rtsp" || source.source_type === "webrtc",
  );

  return (
    <div className="live-feed-grid-panel">
      <div className="live-feed-grid-panel__header">
        <div>
          <p className="eyebrow">Analyst live dashboard</p>
          <h3>Multi-drone feed grid</h3>
          <p>
            Preview cards prioritize RTSP/WebRTC sources and show registered metadata until a
            confirmed latest-frame endpoint is available. Any observations remain unverified until a
            human analyst reviews supporting evidence.
          </p>
        </div>
        <div className="live-feed-grid-panel__summary" aria-label="Feed grid summary">
          <RadioTower aria-hidden="true" />
          <span>
            {sources.length} registered source{sources.length === 1 ? "" : "s"}
          </span>
        </div>
      </div>

      {visibleSources.length === 0 ? (
        <div className="live-feed-empty-state">
          <Camera aria-hidden="true" />
          <strong>No live feeds registered</strong>
          <p>
            Register a simulated, public, or licensed academic video source to populate this grid.
            No targeting, engagement, or action guidance is generated here.
          </p>
        </div>
      ) : (
        <div className="live-feed-grid" aria-label="Current source status feed grid">
          {visibleSources.map((source) => {
            const feedState = getFeedState(source);
            return (
              <article className={`live-feed-card live-feed-card--${feedState.tone}`} key={source.id}>
                <div className="live-feed-card__preview">
                  {source.last_error ? <AlertTriangle aria-hidden="true" /> : <Film aria-hidden="true" />}
                  <span>{feedState.label}</span>
                </div>
                <div className="live-feed-card__body">
                  <div className="live-feed-card__title-row">
                    <div>
                      <p className="eyebrow">{source.source_type}</p>
                      <h4>{source.name}</h4>
                    </div>
                    <span className={`status-pill status-pill--${source.status}`}>{source.status}</span>
                  </div>

                  <p>{feedState.detail}</p>

                  <dl className="live-feed-card__metrics">
                    <div>
                      <dt>Preview</dt>
                      <dd>{formatResolution(source)}</dd>
                    </div>
                    <div>
                      <dt>FPS</dt>
                      <dd>{source.fps?.toFixed(2) ?? "Pending"}</dd>
                    </div>
                    <div>
                      <dt>Duration</dt>
                      <dd>{formatDuration(source.duration_seconds)}</dd>
                    </div>
                  </dl>

                  <div className="action-row live-feed-card__actions">
                    <button
                      type="button"
                      onClick={() => onStart(source.id)}
                      disabled={source.status === "running"}
                    >
                      Start source
                    </button>
                    <button
                      type="button"
                      onClick={() => onStop(source.id)}
                      disabled={source.status !== "running"}
                    >
                      Stop source
                    </button>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {sources.length > visibleSources.length ? (
        <p className="muted">
          Showing {hasStreamSources ? "the first five stream sources" : "the first five sources"}.
          Use the full source table for the complete inventory.
        </p>
      ) : null}
    </div>
  );
}
