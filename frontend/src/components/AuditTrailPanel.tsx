import { useEffect, useState } from "react";

import { listAuditEvents, type AuditEvent, type VideoSource } from "../api/videoSources";

interface AuditTrailPanelProps {
  sources: VideoSource[];
}

export function AuditTrailPanel({ sources }: AuditTrailPanelProps) {
  const [selectedSourceId, setSelectedSourceId] = useState("");
  const [actionFilter, setActionFilter] = useState("");
  const [resourceTypeFilter, setResourceTypeFilter] = useState("");
  const [resourceIdFilter, setResourceIdFilter] = useState("");
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void refreshEvents();
  }, [selectedSourceId, actionFilter, resourceTypeFilter, resourceIdFilter]);

  async function refreshEvents() {
    setError(null);
    try {
      setEvents(
        await listAuditEvents({
          sourceId: selectedSourceId || undefined,
          action: actionFilter.trim() || undefined,
          resourceType: resourceTypeFilter.trim() || undefined,
          resourceId: resourceIdFilter.trim() || undefined,
        }),
      );
    } catch (unknownError) {
      setError(unknownError instanceof Error ? unknownError.message : "Unable to load audit events");
    }
  }

  return (
    <div className="audit-panel">
      <div className="report-controls">
        <label>
          Source filter
          <select value={selectedSourceId} onChange={(event) => setSelectedSourceId(event.target.value)}>
            <option value="">All sources</option>
            {sources.map((source) => (
              <option key={source.id} value={source.id}>
                {source.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Action filter
          <input
            aria-label="Audit action filter"
            placeholder="observation_verification_updated"
            value={actionFilter}
            onChange={(event) => setActionFilter(event.target.value)}
          />
        </label>
        <label>
          Audit resource type
          <input
            aria-label="Audit resource type filter"
            placeholder="visual_observation"
            value={resourceTypeFilter}
            onChange={(event) => setResourceTypeFilter(event.target.value)}
          />
        </label>
        <label>
          Audit resource ID
          <input
            aria-label="Audit resource id filter"
            placeholder="Optional resource id"
            value={resourceIdFilter}
            onChange={(event) => setResourceIdFilter(event.target.value)}
          />
        </label>
        <button type="button" onClick={() => void refreshEvents()}>
          Refresh audit trail
        </button>
      </div>
      <p className="review-message">
        Audit filters help verify observation, movement, alert, AI-draft, and evidence-package review
        changes without exposing private stream credentials.
      </p>
      {error ? <p className="error-banner">{error}</p> : null}
      {events.length === 0 ? <p className="muted">No audit events recorded yet.</p> : null}
      <div className="audit-list">
        {events.map((event) => (
          <article className="audit-card" key={event.id}>
            <header>
              <strong>{event.action.replaceAll("_", " ")}</strong>
              <span>{new Date(event.created_at).toLocaleString()}</span>
            </header>
            <p>
              Actor <strong>{event.actor}</strong> changed {event.resource_type}
              {event.resource_id ? ` ${event.resource_id}` : ""}.
            </p>
            <small>{JSON.stringify(event.details)}</small>
          </article>
        ))}
      </div>
    </div>
  );
}
