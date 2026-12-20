import { AlertTriangle, Camera, Film, RadioTower } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";

import {
  getLatestVideoFrame,
  getMultiFeedHealth,
  getVideoFrameImageUrl,
  type MultiFeedActionResponse,
  type VideoFrame,
  type VideoSource,
} from "../api/videoSources";

interface LiveFeedGridProps {
  sources: VideoSource[];
  onStart: (sourceId: string) => Promise<void>;
  onStop: (sourceId: string) => Promise<void>;
  onStartMultiFeed: (sourceIds: string[]) => Promise<MultiFeedActionResponse>;
  onStopMultiFeed: (sourceIds: string[]) => Promise<MultiFeedActionResponse>;
}

const MAX_GRID_SOURCES = 5;
const LIVE_REFRESH_INTERVAL_MS = 5000;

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
  if (source.health_status === "error") {
    return {
      label: source.health_diagnostic.summary,
      detail: source.health_diagnostic.detail,
      tone: "error",
    };
  }

  if (source.health_status === "stale") {
    return {
      label: source.health_diagnostic.summary,
      detail: source.health_diagnostic.detail,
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
      label: source.health_diagnostic.summary,
      detail: source.health_diagnostic.detail,
      tone: "pending",
    };
  }

  return {
    label: source.health_diagnostic.summary,
    detail: source.health_diagnostic.detail,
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

export function LiveFeedGrid({ sources, onStart, onStop, onStartMultiFeed, onStopMultiFeed }: LiveFeedGridProps) {
  const [sourceSnapshots, setSourceSnapshots] = useState<Record<string, VideoSource>>({});
  const hydratedSources = useMemo(
    () => sources.map((source) => sourceSnapshots[source.id] ?? source),
    [sources, sourceSnapshots],
  );
  const visibleSources = useMemo(() => selectFeedSources(hydratedSources), [hydratedSources]);
  const [latestFrames, setLatestFrames] = useState<Record<string, LatestFramePreview>>({});
  const [lastRefreshAt, setLastRefreshAt] = useState<string | null>(null);
  const [refreshError, setRefreshError] = useState<string | null>(null);
  const [workflowResult, setWorkflowResult] = useState<MultiFeedActionResponse | null>(null);
  const [workflowError, setWorkflowError] = useState<string | null>(null);
  const [workflowPending, setWorkflowPending] = useState<"start" | "stop" | null>(null);
  const hasStreamSources = hydratedSources.some(
    (source) => source.source_type === "rtsp" || source.source_type === "webrtc",
  );
  const visibleStreamSources = visibleSources.filter(
    (source) => source.source_type === "rtsp" || source.source_type === "webrtc",
  );
  const startableVisibleSourceIds = visibleStreamSources
    .filter((source) => source.status !== "running")
    .map((source) => source.id);
  const stoppableVisibleSourceIds = visibleStreamSources
    .filter((source) => source.status === "running")
    .map((source) => source.id);
  const healthCounts = visibleStreamSources.reduce(
    (counts, source) => ({ ...counts, [source.health_status]: counts[source.health_status] + 1 }),
    { healthy: 0, stale: 0, offline: 0, error: 0, pending: 0 } as Record<
      VideoSource["health_status"],
      number
    >,
  );

  async function runWorkflowAction(action: "start" | "stop") {
    const sourceIds = action === "start" ? startableVisibleSourceIds : stoppableVisibleSourceIds;
    if (sourceIds.length === 0) {
      return;
    }

    setWorkflowPending(action);
    setWorkflowError(null);
    try {
      const result =
        action === "start" ? await onStartMultiFeed(sourceIds) : await onStopMultiFeed(sourceIds);
      setWorkflowResult(result);
    } catch (unknownError) {
      setWorkflowError(
        unknownError instanceof Error ? unknownError.message : "Multi-feed workflow failed.",
      );
    } finally {
      setWorkflowPending(null);
    }
  }

  const refreshVisibleEvidence = useCallback(async (signal?: AbortSignal) => {
    const nextSnapshots: Record<string, VideoSource> = {};
    if (hasStreamSources) {
      const health = await getMultiFeedHealth();
      for (const item of health.items) {
        nextSnapshots[item.id] = item;
      }
    }

    const nextVisibleSources = selectFeedSources(
      sources.map((source) => nextSnapshots[source.id] ?? source),
    );
    const sourcesWithFrames = nextVisibleSources.filter((source) => source.extracted_frame_count > 0);
    const frameEntries = await Promise.all(
      sourcesWithFrames.map(async (source) => {
        try {
          const frame = await getLatestVideoFrame(source.id);
          return [
            source.id,
            {
              frame,
              imageUrl: `${getVideoFrameImageUrl(source.id, frame.id)}?refresh=${encodeURIComponent(
                frame.created_at,
              )}`,
            },
          ] as const;
        } catch {
          return null;
        }
      }),
    );
    if (signal?.aborted) {
      return;
    }
    setSourceSnapshots(nextSnapshots);
    setLatestFrames(Object.fromEntries(frameEntries.filter((entry) => entry !== null)));
    setLastRefreshAt(new Date().toLocaleTimeString());
    setRefreshError(null);
  }, [hasStreamSources, sources]);

  useEffect(() => {
    const controller = new AbortController();
    void refreshVisibleEvidence(controller.signal).catch((unknownError) => {
      if (!controller.signal.aborted) {
        setRefreshError(
          unknownError instanceof Error ? unknownError.message : "Live evidence refresh failed.",
        );
      }
    });
    const interval = window.setInterval(() => {
      void refreshVisibleEvidence(controller.signal).catch((unknownError) => {
        if (!controller.signal.aborted) {
          setRefreshError(
            unknownError instanceof Error ? unknownError.message : "Live evidence refresh failed.",
          );
        }
      });
    }, LIVE_REFRESH_INTERVAL_MS);

    return () => {
      controller.abort();
      window.clearInterval(interval);
    };
  }, [refreshVisibleEvidence]);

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
          {lastRefreshAt ? <span>Refreshed {lastRefreshAt}</span> : null}
        </div>
      </div>
      {refreshError ? <p className="error-banner">Live evidence refresh issue: {refreshError}</p> : null}

      <div className="multi-feed-workflow" aria-label="Multi-feed workflow controls">
        <div>
          <p className="eyebrow">Real multi-feed workflow</p>
          <h4>Visible stream controls</h4>
          <p>
            Start or stop up to five visible RTSP/WebRTC feeds together, then refresh health from
            stored frame evidence. This remains a review workflow, not drone tasking or response guidance.
          </p>
        </div>
        <div className="multi-feed-workflow__health" aria-label="Visible stream health summary">
          <span className="status-pill status-pill--healthy">Healthy {healthCounts.healthy}</span>
          <span className="status-pill status-pill--pending">Pending {healthCounts.pending}</span>
          <span className="status-pill status-pill--stale">Stale {healthCounts.stale}</span>
          <span className="status-pill status-pill--offline">Offline {healthCounts.offline}</span>
          <span className="status-pill status-pill--error">Error {healthCounts.error}</span>
        </div>
        <div className="action-row multi-feed-workflow__actions">
          <button
            type="button"
            onClick={() => void runWorkflowAction("start")}
            disabled={workflowPending !== null || startableVisibleSourceIds.length === 0}
          >
            {workflowPending === "start" ? "Starting visible feeds..." : "Start visible feeds"}
          </button>
          <button
            type="button"
            onClick={() => void runWorkflowAction("stop")}
            disabled={workflowPending !== null || stoppableVisibleSourceIds.length === 0}
          >
            {workflowPending === "stop" ? "Stopping running feeds..." : "Stop running feeds"}
          </button>
        </div>
        {workflowResult ? (
          <div className="multi-feed-workflow__result" role="status">
            <strong>
              {workflowResult.action === "start" ? "Started" : "Stopped"} {workflowResult.affected_count} of{" "}
              {workflowResult.requested_count} visible feed{workflowResult.requested_count === 1 ? "" : "s"}.
            </strong>
            <ul>
              {workflowResult.items.map((item) => (
                <li key={item.source.id}>
                  {item.source.name}: {item.message}
                </li>
              ))}
            </ul>
            <p className="muted">{workflowResult.safety_boundary}</p>
          </div>
        ) : null}
        {workflowError ? <p className="error-banner">{workflowError}</p> : null}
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
                  ) : source.health_status === "error" ? (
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
                  <div className="live-feed-card__diagnostic">
                    <strong>Operator diagnostic</strong>
                    <span>{source.health_diagnostic.operator_next_step}</span>
                  </div>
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
