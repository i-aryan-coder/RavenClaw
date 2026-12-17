import { AlertTriangle, Camera, Film, RadioTower } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import {
  getLatestVideoFrame,
  getVideoFrameImageUrl,
  type VideoFrame,
  type VideoSource,
} from "../api/videoSources";

interface LiveFeedGridProps {
  sources: VideoSource[];
  onStart: (sourceId: string) => Promise<void>;
  onStop: (sourceId: string) => Promise<void>;
}

const MAX_GRID_SOURCES = 5;

interface LatestFramePreview {
  frame: VideoFrame;
  imageUrl: string;
}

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
  if (source.health_status === "error" || source.last_error) {
    return {
      label: "Degraded",
      detail: source.last_error ?? "Source reported an error state.",
      tone: "error",
    };
  }

  if (source.health_status === "stale") {
    return {
      label: "Stale latest frame",
      detail: `${Math.round(source.seconds_since_latest_frame ?? 0)}s since latest stored frame.`,
      tone: "pending",
    };
  }

  if (source.extracted_frame_count > 0) {
    return {
      label: source.health_status === "healthy" ? "Frame evidence healthy" : "Metadata ready",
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
  const frameBackedSources = sources.filter(
    (source) => source.extracted_frame_count > 0 && !streamSources.some((stream) => stream.id === source.id),
  );
  const remainingSources = sources.filter(
    (source) =>
      !streamSources.some((stream) => stream.id === source.id) &&
      !frameBackedSources.some((frameBacked) => frameBacked.id === source.id),
  );

  return [...streamSources, ...frameBackedSources, ...remainingSources].slice(0, MAX_GRID_SOURCES);
}

export function LiveFeedGrid({ sources, onStart, onStop }: LiveFeedGridProps) {
  const visibleSources = useMemo(() => selectFeedSources(sources), [sources]);
  const [latestFrames, setLatestFrames] = useState<Record<string, LatestFramePreview>>({});
  const hasStreamSources = sources.some(
    (source) => source.source_type === "rtsp" || source.source_type === "webrtc",
  );

  useEffect(() => {
    let isMounted = true;
    const sourcesWithFrames = visibleSources.filter((source) => source.extracted_frame_count > 0);

    if (sourcesWithFrames.length === 0) {
      setLatestFrames({});
      return () => {
        isMounted = false;
      };
    }

    Promise.all(
      sourcesWithFrames.map(async (source) => {
        try {
          const frame = await getLatestVideoFrame(source.id);
          return [source.id, { frame, imageUrl: getVideoFrameImageUrl(source.id, frame.id) }] as const;
        } catch {
          return null;
        }
      }),
    ).then((entries) => {
      if (!isMounted) {
        return;
      }
      setLatestFrames(Object.fromEntries(entries.filter((entry) => entry !== null)));
    });

    return () => {
      isMounted = false;
    };
  }, [visibleSources]);

  return (
    <div className="live-feed-grid-panel">
      <div className="live-feed-grid-panel__header">
        <div>
          <p className="eyebrow">Analyst live dashboard</p>
          <h3>Multi-drone feed grid</h3>
          <p>
            Preview cards prioritize RTSP/WebRTC sources, then frame-backed sources with confirmed
            latest-frame evidence. Any observations remain unverified until a human analyst reviews
            supporting evidence.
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
            const latestFrame = latestFrames[source.id];
            return (
              <article className={`live-feed-card live-feed-card--${feedState.tone}`} key={source.id}>
                <div className="live-feed-card__preview">
                  {latestFrame ? (
                    <img
                      src={latestFrame.imageUrl}
                      alt={`Latest reviewed frame candidate for ${source.name}`}
                    />
                  ) : source.last_error ? (
                    <AlertTriangle aria-hidden="true" />
                  ) : (
                    <Film aria-hidden="true" />
                  )}
                  <span>{latestFrame ? "Latest frame preview" : feedState.label}</span>
                </div>
                <div className="live-feed-card__body">
                  <div className="live-feed-card__title-row">
                    <div>
                      <p className="eyebrow">{source.source_type}</p>
                      <h4>{source.name}</h4>
                    </div>
                    <span className={`status-pill status-pill--${source.status}`}>{source.status}</span>
                  </div>
                  <span className={`status-pill status-pill--${source.health_status}`}>
                    {source.health_status}
                  </span>

                  <p>{feedState.detail}</p>
                  {latestFrame ? (
                    <p className="muted">
                      Frame {latestFrame.frame.frame_index} at {latestFrame.frame.timestamp_seconds.toFixed(2)}s.
                      Preview only; analyst verification is still required.
                    </p>
                  ) : null}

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
          Showing {hasStreamSources ? "stream sources first, then frame-backed sources" : "the first five sources"}.
          Use the full source table for the complete inventory.
        </p>
      ) : null}
    </div>
  );
}
