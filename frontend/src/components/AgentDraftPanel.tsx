import { useEffect, useState } from "react";

import {
  generateAgentDraft,
  listAgentDrafts,
  reviewAgentDraft,
  type AgentAnalysisDraft,
  type AgentDraftReviewStatus,
  type VideoSource,
} from "../api/videoSources";

interface AgentDraftPanelProps {
  sources: VideoSource[];
}

function formatLabel(value: string): string {
  return value.replaceAll("_", " ");
}

export function AgentDraftPanel({ sources }: AgentDraftPanelProps) {
  const sourceOptions = sources.filter((source) => source.extracted_frame_count > 0);
  const [selectedSourceId, setSelectedSourceId] = useState("");
  const [drafts, setDrafts] = useState<AgentAnalysisDraft[]>([]);
  const [includeUnverified, setIncludeUnverified] = useState(true);
  const [reviewer, setReviewer] = useState("analyst");
  const [reviewNote, setReviewNote] = useState("");
  const [isGenerating, setIsGenerating] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedSourceId && sourceOptions.length > 0) {
      setSelectedSourceId(sourceOptions[0].id);
    }
  }, [selectedSourceId, sourceOptions]);

  useEffect(() => {
    if (!selectedSourceId) {
      setDrafts([]);
      return;
    }
    listAgentDrafts(selectedSourceId)
      .then(setDrafts)
      .catch((error: unknown) => {
        setMessage(error instanceof Error ? error.message : "Failed to load AI drafts.");
      });
  }, [selectedSourceId]);

  async function handleGenerateDraft() {
    if (!selectedSourceId) {
      return;
    }
    setIsGenerating(true);
    setMessage(null);
    try {
      const draft = await generateAgentDraft({
        source_id: selectedSourceId,
        include_unverified: includeUnverified,
        max_observations: 25,
        max_historical_records: 10,
      });
      setDrafts((current) => [draft, ...current]);
      setMessage("AI draft generated for analyst review.");
    } catch (error: unknown) {
      setMessage(error instanceof Error ? error.message : "Failed to generate AI draft.");
    } finally {
      setIsGenerating(false);
    }
  }

  async function handleReviewDraft(draftId: string, reviewStatus: AgentDraftReviewStatus) {
    setMessage(null);
    try {
      const updated = await reviewAgentDraft(draftId, {
        review_status: reviewStatus,
        reviewed_by: reviewer.trim() || "analyst",
        review_note: reviewNote.trim() || null,
      });
      setDrafts((current) => current.map((draft) => (draft.id === updated.id ? updated : draft)));
      setMessage("Draft review saved.");
    } catch (error: unknown) {
      setMessage(error instanceof Error ? error.message : "Failed to save draft review.");
    }
  }

  if (sourceOptions.length === 0) {
    return <p className="empty-state">Extract frames and run detection before AI draft generation.</p>;
  }

  return (
    <div className="agent-draft-panel">
      <p className="review-message">
        AI-generated drafts are evidence-bounded working notes and require human analyst review.
      </p>
      {message ? <p className="review-message">{message}</p> : null}
      <div className="report-controls">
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
        <label className="checkbox-row">
          <input
            type="checkbox"
            checked={includeUnverified}
            onChange={(event) => setIncludeUnverified(event.target.checked)}
          />
          Include unverified observations as provisional evidence
        </label>
        <button type="button" onClick={handleGenerateDraft} disabled={isGenerating}>
          {isGenerating ? "Generating..." : "Generate AI draft"}
        </button>
      </div>
      <div className="review-controls">
        <label>
          Reviewer
          <input value={reviewer} onChange={(event) => setReviewer(event.target.value)} />
        </label>
        <label>
          Review note
          <textarea value={reviewNote} onChange={(event) => setReviewNote(event.target.value)} />
        </label>
      </div>

      <div className="report-list">
        {drafts.length === 0 ? <p className="empty-state">No AI drafts generated yet.</p> : null}
        {drafts.map((draft) => (
          <article className="report-card agent-draft-card" key={draft.id}>
            <header>
              <h3>AI-generated draft — requires analyst review</h3>
              <span>{new Date(draft.created_at).toLocaleString()}</span>
            </header>
            <div className="report-metrics">
              <span>{formatLabel(draft.status)}</span>
              <span>{formatLabel(draft.review_status)}</span>
              <span>{draft.model_name}</span>
              <span>{draft.evidence.length} evidence items</span>
            </div>
            <p>{draft.draft_summary}</p>
            <dl className="report-sections">
              <div>
                <dt>Analysis</dt>
                <dd>{draft.draft_analysis}</dd>
              </div>
              <div>
                <dt>Observed facts</dt>
                <dd>{draft.observed_facts}</dd>
              </div>
              <div>
                <dt>Historical context</dt>
                <dd>{draft.historical_context}</dd>
              </div>
              <div>
                <dt>Uncertainty</dt>
                <dd>{draft.uncertainty_notes}</dd>
              </div>
            </dl>
            {draft.unsupported_claims.length > 0 ? (
              <div className="unsupported-claims">
                <strong>Unsupported or validation issues</strong>
                <ul>
                  {draft.unsupported_claims.map((claim) => (
                    <li key={claim}>{claim}</li>
                  ))}
                </ul>
              </div>
            ) : null}
            <details>
              <summary>Citations ({draft.citations.length})</summary>
              <ul className="context-list">
                {draft.citations.map((citation) => (
                  <li key={`${draft.id}-${citation.evidence_ids.join("-")}-${citation.claim}`}>
                    <strong>{citation.claim}</strong>
                    <span>{citation.evidence_ids.join(", ")}</span>
                  </li>
                ))}
              </ul>
            </details>
            <details>
              <summary>Evidence packet ({draft.evidence.length})</summary>
              <ul className="context-list">
                {draft.evidence.map((item) => (
                  <li key={item.id}>
                    <strong>{item.label}</strong>
                    <span>{formatLabel(item.kind)}</span>
                    <em>{item.text}</em>
                  </li>
                ))}
              </ul>
            </details>
            <div className="review-actions">
              <button type="button" onClick={() => handleReviewDraft(draft.id, "approved")}>
                Approve
              </button>
              <button type="button" onClick={() => handleReviewDraft(draft.id, "needs_revision")}>
                Needs revision
              </button>
              <button type="button" onClick={() => handleReviewDraft(draft.id, "rejected")}>
                Reject
              </button>
            </div>
          </article>
        ))}
      </div>
    </div>
  );
}
