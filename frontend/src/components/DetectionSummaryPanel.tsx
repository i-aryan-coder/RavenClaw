import { type ObservationSummary, type VideoSource } from "../api/videoSources";

interface DetectionSummaryPanelProps {
  sources: VideoSource[];
  summaries: Record<string, ObservationSummary>;
}

function formatCategory(category: string): string {
  return category.replaceAll("_", " ");
}

export function DetectionSummaryPanel({ sources, summaries }: DetectionSummaryPanelProps) {
  const sourcesWithObservations = sources.filter(
    (source) => (summaries[source.id]?.total_observations ?? 0) > 0,
  );

  if (sourcesWithObservations.length === 0) {
    return (
      <p className="empty-state">
        No visual observations yet. Extract frames from a source, then run the Phase 2 baseline
        detector.
      </p>
    );
  }

  return (
    <div className="summary-grid">
      {sourcesWithObservations.map((source) => {
        const summary = summaries[source.id];
        return (
          <article className="summary-card" key={source.id}>
            <h3>{source.name}</h3>
            <p>{summary.total_observations} unverified observations found.</p>
            <ul>
              {summary.categories.map((category) => (
                <li key={category.category}>
                  <span>{formatCategory(category.category)}</span>
                  <strong>{category.count}</strong>
                  <em>{Math.round(category.max_confidence * 100)}% max confidence</em>
                </li>
              ))}
            </ul>
          </article>
        );
      })}
    </div>
  );
}
