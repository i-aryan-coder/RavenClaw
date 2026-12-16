import { useEffect, useMemo, useState } from "react";

import {
  askOperatorAssistant,
  exportOperatorEvidencePackage,
  listOperatorInteractions,
  type OperatorAssistantResponse,
  type VideoSource,
} from "../api/videoSources";

interface OperatorAssistantPanelProps {
  sources: VideoSource[];
}

export function OperatorAssistantPanel({ sources }: OperatorAssistantPanelProps) {
  const [selectedSourceId, setSelectedSourceId] = useState("");
  const [question, setQuestion] = useState(
    "What should I review next and what evidence supports the summary?",
  );
  const [includeUnverified, setIncludeUnverified] = useState(false);
  const [interactions, setInteractions] = useState<OperatorAssistantResponse[]>([]);
  const [activeInteraction, setActiveInteraction] = useState<OperatorAssistantResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const selectedSource = useMemo(
    () => sources.find((source) => source.id === selectedSourceId) ?? null,
    [selectedSourceId, sources],
  );

  useEffect(() => {
    if (!selectedSourceId && sources[0]) {
      setSelectedSourceId(sources[0].id);
    }
  }, [selectedSourceId, sources]);

  useEffect(() => {
    if (!selectedSourceId) {
      setInteractions([]);
      setActiveInteraction(null);
      return;
    }

    let isMounted = true;
    listOperatorInteractions(selectedSourceId)
      .then((items) => {
        if (isMounted) {
          setInteractions(items);
          setActiveInteraction(items[0] ?? null);
        }
      })
      .catch((unknownError: unknown) => {
        if (isMounted) {
          setError(
            unknownError instanceof Error
              ? unknownError.message
              : "Unable to load operator interactions",
          );
        }
      });
    return () => {
      isMounted = false;
    };
  }, [selectedSourceId]);

  async function handleAsk() {
    if (!selectedSourceId || !question.trim()) {
      return;
    }
    setIsLoading(true);
    setError(null);
    try {
      const response = await askOperatorAssistant({
        source_id: selectedSourceId,
        question: question.trim(),
        include_unverified: includeUnverified,
      });
      setInteractions((current) => [response, ...current]);
      setActiveInteraction(response);
    } catch (unknownError) {
      setError(unknownError instanceof Error ? unknownError.message : "Unable to ask assistant");
    } finally {
      setIsLoading(false);
    }
  }

  return (
    <div className="operator-assistant">
      <div className="operator-assistant__form">
        <p className="muted">
          Provides evidence review, verification steps, and non-kinetic response options only.
          Requests for targeting, engagement, or harm-related guidance are refused.
        </p>
        <label>
          Source
          <select value={selectedSourceId} onChange={(event) => setSelectedSourceId(event.target.value)}>
            {sources.map((source) => (
              <option key={source.id} value={source.id}>
                {source.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Operator question
          <textarea value={question} onChange={(event) => setQuestion(event.target.value)} rows={4} />
        </label>
        <label className="checkbox-row">
          <input
            type="checkbox"
            checked={includeUnverified}
            onChange={(event) => setIncludeUnverified(event.target.checked)}
          />
          Include unverified observations
        </label>
        <button type="button" onClick={handleAsk} disabled={!selectedSourceId || isLoading}>
          {isLoading ? "Reviewing evidence..." : "Ask assistant"}
        </button>
        {selectedSource ? <p className="muted">Selected: {selectedSource.name}</p> : null}
        {error ? <p className="error-banner">{error}</p> : null}
      </div>

      <div className="operator-assistant__history">
        <h3>Recent questions</h3>
        {interactions.length === 0 ? <p className="muted">No operator queries yet.</p> : null}
        {interactions.map((interaction) => (
          <button
            className="history-item"
            key={interaction.id}
            type="button"
            onClick={() => setActiveInteraction(interaction)}
          >
            <span>{interaction.question}</span>
            <small>
              {interaction.status} · {interaction.request_category}
            </small>
          </button>
        ))}
      </div>

      {activeInteraction ? <OperatorAssistantResult interaction={activeInteraction} /> : null}
    </div>
  );
}

function OperatorAssistantResult({ interaction }: { interaction: OperatorAssistantResponse }) {
  const [exportError, setExportError] = useState<string | null>(null);

  async function handleExport() {
    setExportError(null);
    try {
      const evidencePackage = await exportOperatorEvidencePackage(interaction.id);
      const blob = new Blob([JSON.stringify(evidencePackage, null, 2)], {
        type: "application/json",
      });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `evidence-package-${interaction.id}.json`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (unknownError) {
      setExportError(
        unknownError instanceof Error ? unknownError.message : "Unable to export evidence package",
      );
    }
  }

  return (
    <div className="operator-assistant__result">
      <div className="result-header">
        <span className={`status-pill status-pill--${interaction.status}`}>{interaction.status}</span>
        <span>{interaction.request_category.replaceAll("_", " ")}</span>
      </div>
      <button type="button" onClick={handleExport}>
        Export evidence package
      </button>
      {exportError ? <p className="error-banner">{exportError}</p> : null}
      <h3>Assistant answer</h3>
      <p>{interaction.answer}</p>
      {interaction.refusal_reason ? (
        <p className="warning-note">Refusal reason: {interaction.refusal_reason}</p>
      ) : null}
      <SectionList title="Recommended review steps" items={interaction.recommended_review_steps} />
      <SectionList title="Non-kinetic response options" items={interaction.response_options} />
      <SectionList title="Uncertainty notes" items={interaction.uncertainty_notes} />
      <h3>Citations</h3>
      {interaction.citations.length === 0 ? <p className="muted">No citations available.</p> : null}
      {interaction.citations.map((citation, index) => (
        <div className="citation-card" key={`${citation.claim}-${index}`}>
          <strong>{citation.claim}</strong>
          <p>{citation.evidence_ids.join(", ")}</p>
        </div>
      ))}
      <h3>Evidence packet</h3>
      <div className="evidence-grid">
        {interaction.evidence.map((item) => (
          <article className="evidence-card" key={`${item.kind}-${item.id}`}>
            <strong>{item.label}</strong>
            <small>{item.kind}</small>
            <p>{item.text}</p>
          </article>
        ))}
      </div>
    </div>
  );
}

function SectionList({ title, items }: { title: string; items: string[] }) {
  return (
    <section>
      <h3>{title}</h3>
      {items.length === 0 ? <p className="muted">None recorded.</p> : null}
      <ul>
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </section>
  );
}
