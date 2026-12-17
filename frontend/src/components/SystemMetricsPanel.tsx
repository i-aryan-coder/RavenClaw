import { useEffect, useState } from "react";

import {
  getSystemMetricsOverview,
  type MetricCount,
  type SystemMetricsOverview,
} from "../api/videoSources";

function MetricList({ items, emptyText }: { items: MetricCount[]; emptyText: string }) {
  if (items.length === 0) {
    return <p className="muted">{emptyText}</p>;
  }

  return (
    <ul className="metric-list">
      {items.map((item) => (
        <li key={item.name}>
          <span>{item.name.replaceAll("_", " ")}</span>
          <strong>{item.count}</strong>
        </li>
      ))}
    </ul>
  );
}

export function SystemMetricsPanel() {
  const [metrics, setMetrics] = useState<SystemMetricsOverview | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void refreshMetrics();
  }, []);

  async function refreshMetrics() {
    setError(null);
    try {
      setMetrics(await getSystemMetricsOverview());
    } catch (unknownError) {
      setError(unknownError instanceof Error ? unknownError.message : "Unable to load metrics");
    }
  }

  return (
    <div className="metrics-panel">
      <div className="report-controls">
        <p className="muted">
          Tracks prototype readiness, analyst verification coverage, assistant safety outcomes, and
          audit activity.
        </p>
        <button type="button" onClick={() => void refreshMetrics()}>
          Refresh metrics
        </button>
      </div>

      {error ? <p className="error-banner">{error}</p> : null}
      {!metrics ? <p className="muted">Loading metrics...</p> : null}

      {metrics ? (
        <>
          <div className="metric-grid">
            <article>
              <span>Sources</span>
              <strong>{metrics.source_count}</strong>
            </article>
            <article>
              <span>Frames</span>
              <strong>{metrics.frame_count}</strong>
            </article>
            <article>
              <span>Observations</span>
              <strong>{metrics.observation_count}</strong>
            </article>
            <article>
              <span>Verified</span>
              <strong>{metrics.verified_observation_count}</strong>
            </article>
            <article>
              <span>Needs review</span>
              <strong>{metrics.needs_review_observation_count}</strong>
            </article>
            <article>
              <span>Rejected</span>
              <strong>{metrics.rejected_observation_count}</strong>
            </article>
            <article>
              <span>Reports</span>
              <strong>{metrics.report_count}</strong>
            </article>
            <article>
              <span>AI drafts</span>
              <strong>{metrics.agent_draft_count}</strong>
            </article>
            <article>
              <span>Operator queries</span>
              <strong>{metrics.operator_interaction_count}</strong>
            </article>
            <article>
              <span>Refusals</span>
              <strong>{metrics.operator_refusal_count}</strong>
            </article>
            <article>
              <span>Audit events</span>
              <strong>{metrics.audit_event_count}</strong>
            </article>
            <article>
              <span>Analyst alerts</span>
              <strong>{metrics.alert_count}</strong>
            </article>
            <article>
              <span>Open alerts</span>
              <strong>{metrics.open_alert_count}</strong>
            </article>
          </div>

          <div className="metrics-breakdown-grid">
            <section>
              <h3>Source statuses</h3>
              <MetricList items={metrics.source_statuses} emptyText="No sources registered." />
            </section>
            <section>
              <h3>Observation categories</h3>
              <MetricList items={metrics.observation_categories} emptyText="No detections yet." />
            </section>
            <section>
              <h3>Verification statuses</h3>
              <MetricList items={metrics.verification_statuses} emptyText="No review data yet." />
            </section>
            <section>
              <h3>Operator request categories</h3>
              <MetricList items={metrics.operator_request_categories} emptyText="No queries yet." />
            </section>
          </div>

          <section className="readiness-card">
            <h3>Readiness warnings</h3>
            {metrics.readiness_warnings.length === 0 ? (
              <p className="muted">No readiness warnings detected.</p>
            ) : (
              <ul>
                {metrics.readiness_warnings.map((warning) => (
                  <li key={warning}>{warning}</li>
                ))}
              </ul>
            )}
          </section>
        </>
      ) : null}
    </div>
  );
}
