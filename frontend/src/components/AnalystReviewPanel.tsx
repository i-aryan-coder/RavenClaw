import { useEffect, useMemo, useState } from "react";

import {
  createAnnotation,
  createHistoricalRecord,
  getHistoricalContext,
  listObservations,
  updateObservationVerification,
  type HistoricalRecord,
  type VerificationStatus,
  type VideoSource,
  type VisualObservation,
} from "../api/videoSources";

interface AnalystReviewPanelProps {
  sources: VideoSource[];
}

const categories = ["vehicle_like", "person_like", "unknown_object"];
const verificationStatuses: VerificationStatus[] = [
  "unverified",
  "needs_review",
  "verified",
  "rejected",
];

function formatLabel(value: string): string {
  return value.replaceAll("_", " ");
}

export function AnalystReviewPanel({ sources }: AnalystReviewPanelProps) {
  const sourceOptions = sources.filter((source) => source.extracted_frame_count > 0);
  const [selectedSourceId, setSelectedSourceId] = useState<string>("");
  const [observations, setObservations] = useState<VisualObservation[]>([]);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [contexts, setContexts] = useState<Record<string, HistoricalRecord[]>>({});
  const [recordTitle, setRecordTitle] = useState("");
  const [recordDescription, setRecordDescription] = useState("");
  const [recordCategory, setRecordCategory] = useState("vehicle_like");
  const [message, setMessage] = useState<string | null>(null);

  const selectedSource = useMemo(
    () => sourceOptions.find((source) => source.id === selectedSourceId),
    [selectedSourceId, sourceOptions],
  );

  useEffect(() => {
    if (!selectedSourceId && sourceOptions.length > 0) {
      setSelectedSourceId(sourceOptions[0].id);
    }
  }, [selectedSourceId, sourceOptions]);

  useEffect(() => {
    if (!selectedSourceId) {
      setObservations([]);
      return;
    }
    listObservations(selectedSourceId, 25)
      .then(setObservations)
      .catch((error: unknown) => {
        setMessage(error instanceof Error ? error.message : "Failed to load observations.");
      });
  }, [selectedSourceId]);

  async function refreshObservations() {
    if (!selectedSourceId) {
      return;
    }
    setObservations(await listObservations(selectedSourceId, 25));
  }

  async function handleVerification(observationId: string, status: VerificationStatus) {
    await updateObservationVerification(observationId, status);
    await refreshObservations();
  }

  async function handleAnnotation(observationId: string) {
    const note = notes[observationId]?.trim();
    if (!note) {
      return;
    }
    await createAnnotation(observationId, "Analyst", note);
    setNotes((current) => ({ ...current, [observationId]: "" }));
    setMessage("Annotation saved.");
  }

  async function handleContext(observationId: string) {
    const response = await getHistoricalContext(observationId);
    setContexts((current) => ({ ...current, [observationId]: response.historical_records }));
  }

  async function handleCreateRecord() {
    if (!recordTitle.trim() || !recordDescription.trim()) {
      return;
    }
    await createHistoricalRecord({
      title: recordTitle.trim(),
      description: recordDescription.trim(),
      category: recordCategory,
      verification_status: "verified",
      confidence: 0.75,
      synthetic_location: selectedSource?.name ?? null,
      source_reference: selectedSource?.uri ?? null,
    });
    setRecordTitle("");
    setRecordDescription("");
    setMessage("Historical record saved for later context retrieval.");
  }

  if (sourceOptions.length === 0) {
    return <p className="empty-state">Extract frames and run detection before analyst review.</p>;
  }

  return (
    <div className="review-panel">
      {message ? <p className="review-message">{message}</p> : null}
      <label className="detector-select">
        Source
        <select value={selectedSourceId} onChange={(event) => setSelectedSourceId(event.target.value)}>
          {sourceOptions.map((source) => (
            <option key={source.id} value={source.id}>
              {source.name}
            </option>
          ))}
        </select>
      </label>

      <div className="historical-form">
        <h3>Add historical record</h3>
        <input
          aria-label="Historical title"
          placeholder="Historical event title"
          value={recordTitle}
          onChange={(event) => setRecordTitle(event.target.value)}
        />
        <select value={recordCategory} onChange={(event) => setRecordCategory(event.target.value)}>
          {categories.map((category) => (
            <option key={category} value={category}>
              {formatLabel(category)}
            </option>
          ))}
        </select>
        <textarea
          aria-label="Historical description"
          placeholder="Evidence-grounded description, source, and timestamp context"
          value={recordDescription}
          onChange={(event) => setRecordDescription(event.target.value)}
        />
        <button type="button" onClick={handleCreateRecord}>
          Save historical record
        </button>
      </div>

      <div className="observation-list">
        {observations.length === 0 ? <p className="empty-state">No observations for this source.</p> : null}
        {observations.map((observation) => (
          <article className="observation-card" key={observation.id}>
            <div>
              <h3>{formatLabel(observation.category)}</h3>
              <p>
                Frame {observation.frame_index} at {observation.timestamp_seconds.toFixed(2)}s ·{" "}
                {Math.round(observation.confidence * 100)}% confidence
              </p>
              <span className={`status-pill status-pill--${observation.verification_status}`}>
                {formatLabel(observation.verification_status)}
              </span>
            </div>
            <div className="review-actions">
              {verificationStatuses.map((status) => (
                <button
                  key={status}
                  type="button"
                  onClick={() => handleVerification(observation.id, status)}
                  disabled={observation.verification_status === status}
                >
                  {formatLabel(status)}
                </button>
              ))}
              <button type="button" onClick={() => handleContext(observation.id)}>
                Historical context
              </button>
            </div>
            <textarea
              aria-label={`Annotation for observation ${observation.id}`}
              placeholder="Add analyst note or verification rationale"
              value={notes[observation.id] ?? ""}
              onChange={(event) =>
                setNotes((current) => ({ ...current, [observation.id]: event.target.value }))
              }
            />
            <button type="button" onClick={() => handleAnnotation(observation.id)}>
              Save annotation
            </button>
            {contexts[observation.id] ? (
              <ul className="context-list">
                {contexts[observation.id].length === 0 ? <li>No matching records found.</li> : null}
                {contexts[observation.id].map((record) => (
                  <li key={record.id}>
                    <strong>{record.title}</strong>
                    <span>{record.description}</span>
                    <em>
                      {formatLabel(record.category)} · {Math.round(record.confidence * 100)}% ·{" "}
                      {formatLabel(record.verification_status)}
                    </em>
                  </li>
                ))}
              </ul>
            ) : null}
          </article>
        ))}
      </div>
    </div>
  );
}
