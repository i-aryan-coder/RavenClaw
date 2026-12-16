import { useEffect, useMemo, useState } from "react";

import {
  listProcessingJobs,
  type ProcessingJob,
  type VideoSource,
} from "../api/videoSources";

interface ProcessingJobsPanelProps {
  sources: VideoSource[];
}

function formatJobType(jobType: string) {
  return jobType.replaceAll("_", " ");
}

function progressPercent(job: ProcessingJob) {
  if (job.progress_total <= 0) {
    return job.status === "completed" ? 100 : 0;
  }
  return Math.min(100, Math.round((job.progress_current / job.progress_total) * 100));
}

export function ProcessingJobsPanel({ sources }: ProcessingJobsPanelProps) {
  const [selectedSourceId, setSelectedSourceId] = useState("");
  const [jobs, setJobs] = useState<ProcessingJob[]>([]);
  const [error, setError] = useState<string | null>(null);

  const sourceNameById = useMemo(
    () => new Map(sources.map((source) => [source.id, source.name])),
    [sources],
  );

  useEffect(() => {
    void refreshJobs(selectedSourceId || undefined);
  }, [selectedSourceId]);

  async function refreshJobs(sourceId?: string) {
    setError(null);
    try {
      setJobs(await listProcessingJobs(sourceId));
    } catch (unknownError) {
      setError(unknownError instanceof Error ? unknownError.message : "Unable to load jobs");
    }
  }

  return (
    <div className="jobs-panel">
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
        <button type="button" onClick={() => void refreshJobs(selectedSourceId || undefined)}>
          Refresh jobs
        </button>
      </div>

      {error ? <p className="error-banner">{error}</p> : null}
      {jobs.length === 0 ? <p className="muted">No processing jobs recorded yet.</p> : null}

      <div className="job-list">
        {jobs.map((job) => {
          const percent = progressPercent(job);
          return (
            <article className="job-card" key={job.id}>
              <header>
                <div>
                  <strong>{formatJobType(job.job_type)}</strong>
                  <span>{job.source_id ? sourceNameById.get(job.source_id) ?? job.source_id : "No source"}</span>
                </div>
                <span className={`status-pill status-pill--${job.status}`}>{job.status}</span>
              </header>
              <div className="progress-track" aria-label={`${percent}% complete`}>
                <div style={{ width: `${percent}%` }} />
              </div>
              <p className="muted">
                {job.message ?? "No status message."} {job.error ? `Error: ${job.error}` : ""}
              </p>
              <small>
                {job.progress_current}/{job.progress_total || "?"} units · created {new Date(job.created_at).toLocaleString()}
              </small>
            </article>
          );
        })}
      </div>
    </div>
  );
}
