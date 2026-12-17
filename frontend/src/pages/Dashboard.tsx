import { ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";

import { fetchHealth, type HealthResponse } from "../api/health";
import {
  createVideoSource,
  getObservationSummary,
  listVideoSources,
  startMultiFeedSources,
  startVideoSource,
  startDetectionRun,
  stopMultiFeedSources,
  stopVideoSource,
  type DetectorName,
  type MultiFeedActionResponse,
  type ObservationSummary,
  type VideoSource,
  type VideoSourceCreate,
} from "../api/videoSources";
import { AgentDraftPanel } from "../components/AgentDraftPanel";
import { AnalystAlertsPanel } from "../components/AnalystAlertsPanel";
import { AnalystReviewPanel } from "../components/AnalystReviewPanel";
import { AuditTrailPanel } from "../components/AuditTrailPanel";
import { DetectionSummaryPanel } from "../components/DetectionSummaryPanel";
import { LiveFeedGrid } from "../components/LiveFeedGrid";
import { MovementEventsPanel } from "../components/MovementEventsPanel";
import { OperatorAssistantPanel } from "../components/OperatorAssistantPanel";
import { ProcessingJobsPanel } from "../components/ProcessingJobsPanel";
import { ReportPanel } from "../components/ReportPanel";
import { RtspRuntimePanel } from "../components/RtspRuntimePanel";
import { SourceRegistrationForm } from "../components/SourceRegistrationForm";
import { StatusCard } from "../components/StatusCard";
import { SystemMetricsPanel } from "../components/SystemMetricsPanel";
import { VideoSourceTable } from "../components/VideoSourceTable";

export function Dashboard() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [sources, setSources] = useState<VideoSource[]>([]);
  const [summaries, setSummaries] = useState<Record<string, ObservationSummary>>({});
  const [detectorName, setDetectorName] = useState<DetectorName>("baseline_cv");
  const [error, setError] = useState<string | null>(null);

  async function refreshSources() {
    const nextSources = await listVideoSources();
    setSources(nextSources);
    await refreshSummaries(nextSources);
  }

  async function refreshSummaries(nextSources: VideoSource[]) {
    const entries = await Promise.all(
      nextSources.map(async (source) => [source.id, await getObservationSummary(source.id)] as const),
    );
    setSummaries(Object.fromEntries(entries));
  }

  async function handleCreateSource(payload: VideoSourceCreate) {
    await createVideoSource(payload);
    await refreshSources();
  }

  async function handleStartSource(sourceId: string) {
    await startVideoSource(sourceId);
    await refreshSources();
  }

  async function handleStopSource(sourceId: string) {
    await stopVideoSource(sourceId);
    await refreshSources();
  }

  async function handleStartMultiFeed(sourceIds: string[]): Promise<MultiFeedActionResponse> {
    const response = await startMultiFeedSources(sourceIds);
    await refreshSources();
    return response;
  }

  async function handleStopMultiFeed(sourceIds: string[]): Promise<MultiFeedActionResponse> {
    const response = await stopMultiFeedSources(sourceIds);
    await refreshSources();
    return response;
  }

  async function handleDetectSource(sourceId: string, selectedDetectorName: DetectorName) {
    await startDetectionRun(sourceId, selectedDetectorName);
    await refreshSources();
  }

  useEffect(() => {
    let isMounted = true;

    Promise.all([fetchHealth(), listVideoSources()])
      .then(async ([healthResponse, sourceResponse]) => {
        const summaryEntries = await Promise.all(
          sourceResponse.map(
            async (source) => [source.id, await getObservationSummary(source.id)] as const,
          ),
        );
        if (isMounted) {
          setHealth(healthResponse);
          setSources(sourceResponse);
          setSummaries(Object.fromEntries(summaryEntries));
        }
      })
      .catch((unknownError: unknown) => {
        if (isMounted) {
          setError(unknownError instanceof Error ? unknownError.message : "Unknown health error");
        }
      });

    return () => {
      isMounted = false;
    };
  }, []);

  return (
    <main className="dashboard-shell">
      <header className="hero">
        <div className="hero__icon" aria-hidden="true">
          <ShieldCheck />
        </div>
        <div>
          <p className="eyebrow">Academic prototype</p>
          <h1>AI Drone Intelligence and Situational Awareness System</h1>
          <p>
            Safe video source registration, frame extraction, visual observation detection,
            optional YOLO review workflows, analyst-led review, and evidence-grounded reporting
            using simulated, public, or licensed academic footage.
          </p>
        </div>
      </header>

      <section className="status-grid" aria-label="System status">
        <StatusCard
          title="Backend"
          value={error ? "unreachable" : health?.status ?? "checking"}
          tone={health?.status === "ok" ? "success" : error ? "warning" : "neutral"}
        />
        <StatusCard
          title="Database"
          value={health?.database ?? "checking"}
          tone={health?.database === "ok" ? "success" : "warning"}
        />
        <StatusCard title="Environment" value={health?.environment ?? "development"} />
      </section>

      {error ? <p className="error-banner">{error}</p> : null}

      <section className="panel-grid">
        <article className="panel">
          <h2>Register a video source</h2>
          <SourceRegistrationForm onSubmit={handleCreateSource} />
        </article>
        <article className="panel">
          <h2>Safety boundary</h2>
          <p>
            This system is limited to simulated, synthetic, or public data and keeps all AI output
            under human analyst review. Detection outputs are unverified observations, not target
            recommendations.
          </p>
        </article>
      </section>

      <section className="panel full-width-panel">
        <RtspRuntimePanel onImported={refreshSources} />
      </section>

      <section className="panel full-width-panel">
        <LiveFeedGrid
          sources={sources}
          onStart={handleStartSource}
          onStop={handleStopSource}
          onStartMultiFeed={handleStartMultiFeed}
          onStopMultiFeed={handleStopMultiFeed}
        />
      </section>

      <section className="panel full-width-panel">
        <h2>Video sources</h2>
        <VideoSourceTable
          sources={sources}
          detectorName={detectorName}
          onDetectorChange={setDetectorName}
          onStart={handleStartSource}
          onStop={handleStopSource}
          onDetect={handleDetectSource}
        />
      </section>

      <section className="panel full-width-panel">
        <h2>Phase 2 visual observation summary</h2>
        <DetectionSummaryPanel sources={sources} summaries={summaries} />
      </section>

      <section className="panel full-width-panel">
        <h2>Phase 4 analyst review and historical context</h2>
        <AnalystReviewPanel sources={sources} />
      </section>

      <section className="panel full-width-panel">
        <h2>Phase 4B movement event history</h2>
        <MovementEventsPanel sources={sources} />
      </section>

      <section className="panel full-width-panel">
        <h2>Phase 4C evidence-bounded analyst alerts</h2>
        <AnalystAlertsPanel sources={sources} />
      </section>

      <section className="panel full-width-panel">
        <h2>Phase 5 evidence-grounded reports</h2>
        <ReportPanel sources={sources} />
      </section>

      <section className="panel full-width-panel">
        <h2>Phase 6 AI draft assistant</h2>
        <AgentDraftPanel sources={sources} />
      </section>

      <section className="panel full-width-panel">
        <h2>Phase 7 operator query assistant</h2>
        <OperatorAssistantPanel sources={sources} />
      </section>

      <section className="panel full-width-panel">
        <h2>Phase 8 audit trail and evidence export</h2>
        <AuditTrailPanel sources={sources} />
      </section>

      <section className="panel full-width-panel">
        <h2>Phase 9 evaluation and readiness metrics</h2>
        <SystemMetricsPanel />
      </section>

      <section className="panel full-width-panel">
        <h2>Phase 10 processing jobs and operations</h2>
        <ProcessingJobsPanel sources={sources} />
      </section>
    </main>
  );
}

