import { type DetectionEvaluationReport, type VideoSource } from "../api/videoSources";

interface DetectorEvaluationPanelProps {
  sources: VideoSource[];
  reports: Record<string, DetectionEvaluationReport>;
  errors: Record<string, string>;
}

function formatLabel(value: string): string {
  return value.replaceAll("_", " ");
}

function formatNullable(value: string | number | null): string {
  return value === null ? "Not provided" : String(value);
}

function formatConfidence(value: number | null): string {
  return value === null ? "No observations" : `${Math.round(value * 100)}%`;
}

function formatPercent(value: number): string {
  return `${value.toFixed(value % 1 === 0 ? 0 : 2)}%`;
}

function hasVerificationCounts(report: DetectionEvaluationReport): boolean {
  const counts = report.verification_counts;
  return counts.unverified + counts.needs_review + counts.verified + counts.rejected > 0;
}

export function DetectorEvaluationPanel({ sources, reports, errors }: DetectorEvaluationPanelProps) {
  if (sources.length === 0) {
    return <p className="empty-state">Register a video source before reviewing detector evaluation reports.</p>;
  }

  return (
    <div className="detector-evaluation-panel">
      <p>
        Backend detector reports summarize stored observations for human evidence review. Values are
        rendered from the local API and remain read-only in this dashboard.
      </p>
      <div className="detector-evaluation-grid">
        {sources.map((source) => {
          const report = reports[source.id];
          const error = errors[source.id];

          return (
            <article className="detector-evaluation-card" key={source.id}>
              <header>
                <h3>{source.name}</h3>
                {report?.run_status ? (
                  <span className={`status-pill status-pill--${report.run_status}`}>
                    {formatLabel(report.run_status)}
                  </span>
                ) : null}
              </header>

              {error ? <p className="empty-state">{error}</p> : null}

              {!error && !report ? <p className="empty-state">Loading detector evaluation report.</p> : null}

              {report ? (
                <>
                  <dl className="detector-evaluation-metrics">
                    <div>
                      <dt>Detector</dt>
                      <dd>
                        {report.detector_name ?? "No detection run"}
                        {report.detector_version ? ` · ${report.detector_version}` : ""}
                      </dd>
                    </div>
                    <div>
                      <dt>Selected run</dt>
                      <dd>{report.selected_run_id ?? "None"}</dd>
                    </div>
                    <div>
                      <dt>Processed frames</dt>
                      <dd>
                        {report.processed_frames} / {report.total_frames}
                      </dd>
                    </div>
                    <div>
                      <dt>Observations</dt>
                      <dd>{report.observation_count}</dd>
                    </div>
                    <div>
                      <dt>Human review coverage</dt>
                      <dd>{formatPercent(report.review_coverage_percent)}</dd>
                    </div>
                    <div>
                      <dt>Low confidence observations</dt>
                      <dd>
                        {report.low_confidence_count} below {formatConfidence(report.low_confidence_threshold)}
                      </dd>
                    </div>
                    <div>
                      <dt>Detector config</dt>
                      <dd>
                        Threshold {formatNullable(report.detector_config.confidence_threshold)} · Frame limit{" "}
                        {formatNullable(report.detector_config.frame_limit)}
                      </dd>
                    </div>
                    <div>
                      <dt>Confidence range</dt>
                      <dd>
                        {formatConfidence(report.confidence.min_confidence)} to{" "}
                        {formatConfidence(report.confidence.max_confidence)} · Average{" "}
                        {formatConfidence(report.confidence.average_confidence)}
                      </dd>
                    </div>
                  </dl>

                  {report.run_last_error ? (
                    <p className="detector-evaluation-warning">
                      Detector run reported an error. Details are kept in local processing logs.
                    </p>
                  ) : null}

                  {hasVerificationCounts(report) ? (
                    <section>
                      <h4>Verification counts</h4>
                      <ul className="metric-list">
                        <li>
                          <span>Unverified</span>
                          <strong>{report.verification_counts.unverified}</strong>
                        </li>
                        <li>
                          <span>Needs review</span>
                          <strong>{report.verification_counts.needs_review}</strong>
                        </li>
                        <li>
                          <span>Verified</span>
                          <strong>{report.verification_counts.verified}</strong>
                        </li>
                        <li>
                          <span>Rejected</span>
                          <strong>{report.verification_counts.rejected}</strong>
                        </li>
                      </ul>
                    </section>
                  ) : null}

                  {report.category_counts.length > 0 ? (
                    <section>
                      <h4>Observation categories</h4>
                      <ul className="metric-list">
                        {report.category_counts.map((item) => (
                          <li key={item.name}>
                            <span>{formatLabel(item.name)}</span>
                            <strong>{item.count}</strong>
                          </li>
                        ))}
                      </ul>
                    </section>
                  ) : null}

                  {report.confidence_bands.length > 0 ? (
                    <section>
                      <h4>Confidence bands</h4>
                      <ul className="metric-list">
                        {report.confidence_bands.map((item) => (
                          <li key={item.name}>
                            <span>{formatLabel(item.name)}</span>
                            <strong>{item.count}</strong>
                          </li>
                        ))}
                      </ul>
                    </section>
                  ) : null}

                  <section>
                    <h4>Recommended review steps</h4>
                    <ul className="detector-evaluation-steps">
                      {report.recommended_review_steps.map((step) => (
                        <li key={step}>{step}</li>
                      ))}
                    </ul>
                  </section>

                  <p className="detector-evaluation-boundary">{report.safety_boundary}</p>
                </>
              ) : null}
            </article>
          );
        })}
      </div>
    </div>
  );
}
