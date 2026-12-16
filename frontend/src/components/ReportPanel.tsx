import { useEffect, useState } from "react";

import {
  generateIntelligenceReport,
  listIntelligenceReports,
  type IntelligenceReport,
  type VideoSource,
} from "../api/videoSources";

interface ReportPanelProps {
  sources: VideoSource[];
}

function formatLabel(value: string): string {
  return value.replaceAll("_", " ");
}

export function ReportPanel({ sources }: ReportPanelProps) {
  const sourceOptions = sources.filter((source) => source.extracted_frame_count > 0);
  const [selectedSourceId, setSelectedSourceId] = useState("");
  const [reports, setReports] = useState<IntelligenceReport[]>([]);
  const [includeUnverified, setIncludeUnverified] = useState(true);
  const [isGenerating, setIsGenerating] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedSourceId && sourceOptions.length > 0) {
      setSelectedSourceId(sourceOptions[0].id);
    }
  }, [selectedSourceId, sourceOptions]);

  useEffect(() => {
    if (!selectedSourceId) {
      setReports([]);
      return;
    }
    listIntelligenceReports(selectedSourceId)
      .then(setReports)
      .catch((error: unknown) => {
        setMessage(error instanceof Error ? error.message : "Failed to load reports.");
      });
  }, [selectedSourceId]);

  async function handleGenerateReport() {
    if (!selectedSourceId) {
      return;
    }
    setIsGenerating(true);
    setMessage(null);
    try {
      const report = await generateIntelligenceReport({
        source_id: selectedSourceId,
        include_unverified: includeUnverified,
        max_observations: 25,
        max_historical_records: 10,
      });
      setReports((current) => [report, ...current]);
      setMessage("Evidence-grounded report generated.");
    } catch (error: unknown) {
      setMessage(error instanceof Error ? error.message : "Failed to generate report.");
    } finally {
      setIsGenerating(false);
    }
  }

  if (sourceOptions.length === 0) {
    return <p className="empty-state">Extract frames and run detection before report generation.</p>;
  }

  return (
    <div className="report-panel">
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
        <button type="button" onClick={handleGenerateReport} disabled={isGenerating}>
          {isGenerating ? "Generating..." : "Generate report"}
        </button>
      </div>

      <div className="report-list">
        {reports.length === 0 ? <p className="empty-state">No reports generated yet.</p> : null}
        {reports.map((report) => (
          <article className="report-card" key={report.id}>
            <header>
              <h3>{report.title}</h3>
              <span>{new Date(report.created_at).toLocaleString()}</span>
            </header>
            <p>{report.summary}</p>
            <dl className="report-sections">
              <div>
                <dt>Observed facts</dt>
                <dd>{report.observed_facts}</dd>
              </div>
              <div>
                <dt>Historical context</dt>
                <dd>{report.historical_context}</dd>
              </div>
              <div>
                <dt>Review flags</dt>
                <dd>{report.review_flags}</dd>
              </div>
              <div>
                <dt>Uncertainty</dt>
                <dd>{report.uncertainty_notes}</dd>
              </div>
            </dl>
            <div className="report-metrics" aria-label="Report metrics">
              <span>{report.observation_count} observations</span>
              <span>{report.verified_observation_count} verified</span>
              <span>{report.historical_record_count} historical records</span>
              <span>{formatLabel(report.generation_method)}</span>
            </div>
            <details>
              <summary>Evidence references ({report.evidence.length})</summary>
              <ul className="context-list">
                {report.evidence.map((item) => (
                  <li key={`${item.kind}-${item.id}`}>
                    <strong>{item.label}</strong>
                    <span>{formatLabel(item.kind)}</span>
                    {item.reference ? <em>{item.reference}</em> : null}
                  </li>
                ))}
              </ul>
            </details>
          </article>
        ))}
      </div>
    </div>
  );
}
