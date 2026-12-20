import { useEffect, useMemo, useState } from "react";

import {
  generateMovementCandidates,
  getMovementEventEvidenceContext,
  listMovementEvents,
  reviewMovementEvent,
  type MovementEvidenceObservation,
  type MovementEventEvidenceContext,
  type MovementEvent,
  type VerificationStatus,
  type VideoSource,
} from "../api/videoSources";

interface MovementEventsPanelProps {
  sources: VideoSource[];
}

const reviewStatuses: VerificationStatus[] = ["needs_review", "verified", "rejected"];

function formatLabel(value: string): string {
  return value.replaceAll("_", " ");
}

function formatTimeRange(event: MovementEvent): string {
  return `${event.start_timestamp_seconds.toFixed(2)}s → ${event.end_timestamp_seconds.toFixed(2)}s`;
}

function formatOptionalNumber(value: number | null, digits = 2): string {
  return value === null ? "Unavailable" : value.toFixed(digits);
}

function formatObservationSummary(observation: MovementEvidenceObservation | null): string {
  if (!observation) {
    return "Observation unavailable";
  }
  return `${formatLabel(observation.category)} at ${observation.timestamp_seconds.toFixed(2)}s · ${Math.round(
    observation.confidence * 100,
  )}% confidence · ${formatLabel(observation.verification_status)}`;
}

export function MovementEventsPanel({ sources }: MovementEventsPanelProps) {
  const [selectedSourceId, setSelectedSourceId] = useState("");
  const [lookbackMinutes, setLookbackMinutes] = useState(30);
  const [events, setEvents] = useState<MovementEvent[]>([]);
  const [safetyBoundary, setSafetyBoundary] = useState<string | null>(null);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [contexts, setContexts] = useState<Record<string, MovementEventEvidenceContext>>({});
  const [message, setMessage] = useState<string | null>(null);

  const sourceOptions = useMemo(
    () => sources.filter((source) => source.extracted_frame_count > 0 || source.source_type !== "file"),
    [sources],
  );

  useEffect(() => {
    if (!selectedSourceId && sourceOptions.length > 0) {
      setSelectedSourceId(sourceOptions[0].id);
    }
  }, [selectedSourceId, sourceOptions]);

  useEffect(() => {
    if (!selectedSourceId) {
      setEvents([]);
      setSafetyBoundary(null);
      return;
    }
    void refreshEvents();
  }, [selectedSourceId, lookbackMinutes]);

  async function refreshEvents() {
    if (!selectedSourceId) {
      return;
    }
    setMessage(null);
    try {
      const response = await listMovementEvents(selectedSourceId, lookbackMinutes);
      setEvents(response.items);
      setSafetyBoundary(response.safety_boundary);
    } catch {
      setMessage("Unable to load movement events. Review local logs for details.");
    }
  }

  async function handleReview(eventId: string, verificationStatus: VerificationStatus) {
    if (!selectedSourceId) {
      return;
    }
    await reviewMovementEvent(selectedSourceId, eventId, verificationStatus, notes[eventId]);
    setNotes((current) => ({ ...current, [eventId]: "" }));
    setMessage("Movement candidate review updated.");
    await refreshEvents();
  }

  async function handleEvidenceContext(eventId: string) {
    if (!selectedSourceId) {
      return;
    }
    setMessage(null);
    try {
      const context = await getMovementEventEvidenceContext(selectedSourceId, eventId);
      setContexts((current) => ({ ...current, [eventId]: context }));
    } catch {
      setMessage("Unable to load evidence context. Review local logs for details.");
    }
  }

  async function handleGenerateCandidates() {
    if (!selectedSourceId) {
      return;
    }
    setMessage(null);
    try {
      const response = await generateMovementCandidates(selectedSourceId, lookbackMinutes);
      await refreshEvents();
      setMessage(
        `Generated ${response.created_count} new movement candidate${response.created_count === 1 ? "" : "s"}; reused ${response.reused_count} existing pair${response.reused_count === 1 ? "" : "s"}.`,
      );
      setSafetyBoundary(response.safety_boundary);
    } catch {
      setMessage("Unable to generate movement candidates. Review local logs for details.");
    }
  }

  if (sourceOptions.length === 0) {
    return (
      <p className="empty-state">
        Register sources and extract frames before reviewing temporal movement candidates.
      </p>
    );
  }

  return (
    <div className="movement-panel">
      <div className="report-controls">
        <label>
          Source
          <select value={selectedSourceId} onChange={(event) => setSelectedSourceId(event.target.value)}>
            {sourceOptions.map((source) => (
              <option key={source.id} value={source.id}>
                {source.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Lookback window
          <select
            value={lookbackMinutes}
            onChange={(event) => setLookbackMinutes(Number(event.target.value))}
          >
            <option value={30}>Last 30 minutes</option>
            <option value={60}>Last hour</option>
            <option value={240}>Last 4 hours</option>
            <option value={1440}>Last 24 hours</option>
          </select>
        </label>
        <button type="button" onClick={() => void refreshEvents()}>
          Refresh movement events
        </button>
        <button type="button" onClick={() => void handleGenerateCandidates()}>
          Generate movement candidates
        </button>
      </div>

      {safetyBoundary ? <p className="review-message">{safetyBoundary}</p> : null}
      {message ? <p className="muted">{message}</p> : null}
      {events.length === 0 ? <p className="empty-state">No movement candidates in this window.</p> : null}

      <div className="movement-event-list">
        {events.map((event) => (
          <article className="movement-event-card" key={event.id}>
            <header>
              <div>
                <strong>{formatLabel(event.category)}</strong>
                <span>{formatLabel(event.event_type)} · {formatTimeRange(event)}</span>
              </div>
              <span className={`status-pill status-pill--${event.verification_status}`}>
                {formatLabel(event.verification_status)}
              </span>
            </header>
            <p>{event.summary}</p>
            <dl className="movement-event-card__metrics">
              <div>
                <dt>Pixel movement</dt>
                <dd>{event.pixel_distance.toFixed(1)}</dd>
              </div>
              <div>
                <dt>Quality score</dt>
                <dd>{formatOptionalNumber(event.quality_score)}</dd>
              </div>
              <div>
                <dt>Confidence delta</dt>
                <dd>{formatOptionalNumber(event.confidence_delta)}</dd>
              </div>
              <div>
                <dt>Delta x/y</dt>
                <dd>
                  {event.bbox_delta.x.toFixed(1)} / {event.bbox_delta.y.toFixed(1)}
                </dd>
              </div>
              <div>
                <dt>Reviewed by</dt>
                <dd>{event.reviewed_by ?? "Pending"}</dd>
              </div>
            </dl>
            {event.quality_note ? (
              <p className="movement-event-card__quality-note">Quality note: {event.quality_note}</p>
            ) : null}
            <textarea
              aria-label={`Movement review note for ${event.id}`}
              placeholder="Add analyst review note or rationale"
              value={notes[event.id] ?? ""}
              onChange={(inputEvent) =>
                setNotes((current) => ({ ...current, [event.id]: inputEvent.target.value }))
              }
            />
            <div className="review-actions">
              {reviewStatuses.map((status) => (
                <button
                  key={status}
                  type="button"
                  disabled={event.verification_status === status}
                  onClick={() => void handleReview(event.id, status)}
                >
                  Mark {formatLabel(status)}
                </button>
              ))}
              <button type="button" onClick={() => void handleEvidenceContext(event.id)}>
                Review evidence context
              </button>
            </div>
            {contexts[event.id] ? <MovementEvidenceContextCard context={contexts[event.id]} /> : null}
          </article>
        ))}
      </div>
    </div>
  );
}

function MovementEvidenceContextCard({ context }: { context: MovementEventEvidenceContext }) {
  return (
    <section className="context-list" aria-label={`Evidence context for movement event ${context.event.id}`}>
      <h4>Evidence context</h4>
      <ul>
        <li>
          <strong>Start observation</strong>
          <span>{formatObservationSummary(context.start_observation)}</span>
        </li>
        <li>
          <strong>End observation</strong>
          <span>{formatObservationSummary(context.end_observation)}</span>
        </li>
      </ul>
      <h4>Matching historical records</h4>
      <ul>
        {context.historical_records.length === 0 ? <li>No matching records found.</li> : null}
        {context.historical_records.map((record) => (
          <li key={record.id}>
            <strong>{record.title}</strong>
            <span>
              {formatLabel(record.category)} · {Math.round(record.confidence * 100)}% ·{" "}
              {formatLabel(record.verification_status)}
            </span>
          </li>
        ))}
      </ul>
      <h4>Linked analyst alerts</h4>
      <ul>
        {context.linked_alerts.length === 0 ? <li>No linked alerts found.</li> : null}
        {context.linked_alerts.map((alert) => (
          <li key={alert.id}>
            <strong>{alert.title}</strong>
            <span>{formatLabel(alert.status)}</span>
          </li>
        ))}
      </ul>
      <p className="review-message">{context.safety_boundary}</p>
    </section>
  );
}
