import { useEffect, useState } from "react";

import { listAuditEvents, type AuditEvent, type VideoSource } from "../api/videoSources";

interface AuditTrailPanelProps {
  sources: VideoSource[];
}

export function AuditTrailPanel({ sources }: AuditTrailPanelProps) {
  const [selectedSourceId, setSelectedSourceId] = useState("");
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void refreshEvents(selectedSourceId || undefined);
  }, [selectedSourceId]);

  async function refreshEvents(sourceId?: string) {
    setError(null);
    try {
      setEvents(await listAuditEvents(sourceId));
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
        <button type="button" onClick={() => void refreshEvents(selectedSourceId || undefined)}>
          Refresh audit trail
        </button>
      </div>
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
