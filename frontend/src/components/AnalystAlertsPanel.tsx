import { useEffect, useMemo, useState } from "react";

import {
  createMovementAlert,
  listAnalystAlerts,
  listMovementEvents,
  updateAnalystAlertStatus,
  type AlertSeverity,
  type AlertStatus,
  type AnalystAlert,
  type MovementEvent,
  type VideoSource,
} from "../api/videoSources";

interface AnalystAlertsPanelProps {
  sources: VideoSource[];
}

const alertStatuses: AlertStatus[] = ["open", "acknowledged", "resolved"];
const alertSeverities: AlertSeverity[] = ["low", "medium", "high"];

function formatLabel(value: string): string {
  return value.replaceAll("_", " ");
}

export function AnalystAlertsPanel({ sources }: AnalystAlertsPanelProps) {
  const [selectedSourceId, setSelectedSourceId] = useState("");
  const [statusFilter, setStatusFilter] = useState<AlertStatus | "">("open");
  const [alerts, setAlerts] = useState<AnalystAlert[]>([]);
  const [movementEvents, setMovementEvents] = useState<MovementEvent[]>([]);
  const [selectedEventId, setSelectedEventId] = useState("");
  const [severity, setSeverity] = useState<AlertSeverity>("medium");
  const [notes, setNotes] = useState<Record<string, string>>({});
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
      setAlerts([]);
      setMovementEvents([]);
      setSelectedEventId("");
      return;
    }
    void refreshAlertsAndEvents();
  }, [selectedSourceId, statusFilter]);

  useEffect(() => {
    if (!selectedEventId && movementEvents.length > 0) {
      setSelectedEventId(movementEvents[0].id);
    }
  }, [movementEvents, selectedEventId]);

  async function refreshAlertsAndEvents() {
    if (!selectedSourceId) {
      return;
    }
    setMessage(null);
    try {
      const [nextAlerts, nextMovementEvents] = await Promise.all([
        listAnalystAlerts(selectedSourceId, statusFilter || undefined),
        listMovementEvents(selectedSourceId, 30),
      ]);
      setAlerts(nextAlerts);
      setMovementEvents(nextMovementEvents.items);
    } catch (unknownError) {
      setMessage(unknownError instanceof Error ? unknownError.message : "Unable to load analyst alerts.");
    }
  }

  async function handleCreateAlert() {
    if (!selectedSourceId || !selectedEventId) {
      return;
    }
    await createMovementAlert(selectedSourceId, selectedEventId, severity, notes[selectedEventId]);
    setNotes((current) => ({ ...current, [selectedEventId]: "" }));
    setMessage("Movement alert created for human analyst review.");
    await refreshAlertsAndEvents();
  }

  async function handleStatusUpdate(alertId: string, nextStatus: AlertStatus) {
    await updateAnalystAlertStatus(alertId, nextStatus, notes[alertId]);
    setNotes((current) => ({ ...current, [alertId]: "" }));
    setMessage("Analyst alert status updated.");
    await refreshAlertsAndEvents();
  }

  if (sourceOptions.length === 0) {
    return <p className="empty-state">Register live sources before creating evidence-bounded alerts.</p>;
  }

  return (
    <div className="alerts-panel">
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
          Status filter
          <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value as AlertStatus | "")}>
            <option value="">All alerts</option>
            {alertStatuses.map((status) => (
              <option key={status} value={status}>
                {formatLabel(status)}
              </option>
            ))}
          </select>
        </label>
        <button type="button" onClick={() => void refreshAlertsAndEvents()}>
          Refresh alerts
        </button>
      </div>

      <p className="review-message">
        Analyst alerts are evidence triage for human review only; they do not identify targets,
        recommend engagement, or provide operational direction.
      </p>
      {message ? <p className="muted">{message}</p> : null}

      <section className="alert-create-card">
        <h3>Create alert from movement evidence</h3>
        {movementEvents.length === 0 ? <p className="muted">No movement events available in the last 30 minutes.</p> : null}
        {movementEvents.length > 0 ? (
          <>
            <label>
              Movement event
              <select value={selectedEventId} onChange={(event) => setSelectedEventId(event.target.value)}>
                {movementEvents.map((event) => (
                  <option key={event.id} value={event.id}>
                    {formatLabel(event.category)} · {event.start_timestamp_seconds.toFixed(1)}s to{" "}
                    {event.end_timestamp_seconds.toFixed(1)}s · {event.pixel_distance.toFixed(1)}px
                  </option>
                ))}
              </select>
            </label>
            <label>
              Severity
              <select value={severity} onChange={(event) => setSeverity(event.target.value as AlertSeverity)}>
                {alertSeverities.map((nextSeverity) => (
                  <option key={nextSeverity} value={nextSeverity}>
                    {formatLabel(nextSeverity)}
                  </option>
                ))}
              </select>
            </label>
            <textarea
              aria-label="Movement alert note"
              placeholder="Optional analyst note for this alert"
              value={notes[selectedEventId] ?? ""}
              onChange={(event) => setNotes((current) => ({ ...current, [selectedEventId]: event.target.value }))}
            />
            <button type="button" onClick={() => void handleCreateAlert()}>
              Create movement alert
            </button>
          </>
        ) : null}
      </section>

      {alerts.length === 0 ? <p className="empty-state">No analyst alerts match this filter.</p> : null}
      <div className="alert-list">
        {alerts.map((alert) => (
          <article className="alert-card" key={alert.id}>
            <header>
              <div>
                <strong>{alert.title}</strong>
                <span>{formatLabel(alert.alert_type)} · evidence {alert.evidence_resource_id}</span>
              </div>
              <span className={`status-pill status-pill--${alert.status}`}>{formatLabel(alert.status)}</span>
            </header>
            <p>{alert.summary}</p>
            <dl className="movement-event-card__metrics">
              <div>
                <dt>Severity</dt>
                <dd>{formatLabel(alert.severity)}</dd>
              </div>
              <div>
                <dt>Evidence type</dt>
                <dd>{formatLabel(alert.evidence_resource_type)}</dd>
              </div>
              <div>
                <dt>Acknowledged by</dt>
                <dd>{alert.acknowledged_by ?? "Pending"}</dd>
              </div>
            </dl>
            <p className="movement-event-card__quality-note">
              Review step: {alert.recommended_review_step}
            </p>
            <p className="movement-event-card__quality-note">Safety: {alert.safety_boundary}</p>
            <textarea
              aria-label={`Alert status note for ${alert.id}`}
              placeholder="Add acknowledgement or resolution note"
              value={notes[alert.id] ?? ""}
              onChange={(event) => setNotes((current) => ({ ...current, [alert.id]: event.target.value }))}
            />
            <div className="review-actions">
              {alertStatuses.map((status) => (
                <button
                  key={status}
                  type="button"
                  disabled={alert.status === status}
                  onClick={() => void handleStatusUpdate(alert.id, status)}
                >
                  Mark {formatLabel(status)}
                </button>
              ))}
            </div>
          </article>
        ))}
      </div>
    </div>
  );
}
