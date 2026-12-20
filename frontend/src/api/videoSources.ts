export type SourceType = "file" | "rtsp" | "webrtc" | "synthetic";
export type SourceStatus = "registered" | "running" | "stopped" | "completed" | "error";
export type SourceHealthStatus = "healthy" | "stale" | "offline" | "error" | "pending";
export type SourceHealthDiagnosticState =
  | "ready"
  | "warming_up"
  | "stale"
  | "offline"
  | "error"
  | "missing_evidence";

export interface SourceHealthDiagnostic {
  state: SourceHealthDiagnosticState;
  summary: string;
  detail: string;
  operator_next_step: string;
  action_required: boolean;
}

export interface VideoSource {
  id: string;
  name: string;
  source_type: SourceType;
  uri: string;
  status: SourceStatus;
  frame_sample_rate: number;
  frame_count: number;
  extracted_frame_count: number;
  width: number | null;
  height: number | null;
  fps: number | null;
  duration_seconds: number | null;
  last_error: string | null;
  health_status: SourceHealthStatus;
  health_diagnostic: SourceHealthDiagnostic;
  latest_frame_at: string | null;
  seconds_since_latest_frame: number | null;
  created_at: string;
  updated_at: string;
}

export interface VideoFrame {
  id: string;
  source_id: string;
  frame_index: number;
  timestamp_seconds: number;
  storage_uri: string | null;
  width: number;
  height: number;
  created_at: string;
}

export interface VideoSourceCreate {
  name: string;
  source_type: SourceType;
  uri: string;
  frame_sample_rate?: number;
}

export interface RtspRuntimeSourcePreview {
  index: number;
  name: string;
  uri_redacted: string;
  valid: boolean;
  issues: string[];
}

export interface RtspRuntimePreviewResponse {
  configured: boolean;
  source_count: number;
  valid_count: number;
  items: RtspRuntimeSourcePreview[];
  issues: string[];
  safety_boundary: string;
}

export interface RtspRuntimeImportItem {
  source_id: string;
  name: string;
  action: "created" | "updated";
  uri_redacted: string;
}

export interface RtspRuntimeImportResponse {
  success: boolean;
  imported_count: number;
  created_count: number;
  updated_count: number;
  items: RtspRuntimeImportItem[];
  message: string;
  safety_boundary: string;
}

export interface MultiFeedActionItem {
  source: VideoSource;
  message: string;
  job: ProcessingJob | null;
}

export interface MultiFeedActionResponse {
  success: boolean;
  action: "start" | "stop";
  requested_count: number;
  affected_count: number;
  items: MultiFeedActionItem[];
  safety_boundary: string;
}

export interface MultiFeedHealthResponse {
  source_count: number;
  running_count: number;
  healthy_count: number;
  stale_count: number;
  pending_count: number;
  error_count: number;
  offline_count: number;
  items: VideoSource[];
  safety_boundary: string;
}

export type DetectionRunStatus = "queued" | "running" | "completed" | "error";
export type DetectorName = "baseline_cv" | "yolo";

export interface DetectionRun {
  id: string;
  source_id: string;
  detector_name: string;
  detector_version: string;
  status: DetectionRunStatus;
  total_frames: number;
  processed_frames: number;
  detection_count: number;
  last_error: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface ObservationCategorySummary {
  category: string;
  count: number;
  max_confidence: number;
}

export interface ObservationSummary {
  source_id: string;
  total_observations: number;
  categories: ObservationCategorySummary[];
}

export interface DetectionEvaluationDetectorConfig {
  confidence_threshold: number | null;
  frame_limit: number | null;
}

export interface DetectionEvaluationConfidenceStats {
  min_confidence: number | null;
  max_confidence: number | null;
  average_confidence: number | null;
}

export interface DetectionEvaluationVerificationCounts {
  unverified: number;
  needs_review: number;
  verified: number;
  rejected: number;
}

export interface DetectionEvaluationReport {
  source_id: string;
  selected_run_id: string | null;
  detector_name: string | null;
  detector_version: string | null;
  detector_config: DetectionEvaluationDetectorConfig;
  run_status: DetectionRunStatus | null;
  run_last_error: string | null;
  total_frames: number;
  processed_frames: number;
  observation_count: number;
  category_counts: MetricCount[];
  confidence: DetectionEvaluationConfidenceStats;
  verification_counts: DetectionEvaluationVerificationCounts;
  review_coverage_percent: number;
  low_confidence_threshold: number;
  low_confidence_count: number;
  confidence_bands: MetricCount[];
  recommended_review_steps: string[];
  safety_boundary: string;
}

export type VerificationStatus = "unverified" | "verified" | "rejected" | "needs_review";
export type AlertSeverity = "low" | "medium" | "high";
export type AlertStatus = "open" | "acknowledged" | "resolved";

export interface VisualObservation {
  id: string;
  run_id: string;
  source_id: string;
  frame_id: string;
  frame_index: number;
  timestamp_seconds: number;
  category: string;
  label: string;
  confidence: number;
  bbox_x: number;
  bbox_y: number;
  bbox_width: number;
  bbox_height: number;
  evidence_uri: string | null;
  verification_status: VerificationStatus;
  created_at: string;
}

export interface MovementEvent {
  id: string;
  source_id: string;
  tracked_object_id: string | null;
  start_observation_id: string | null;
  end_observation_id: string | null;
  start_timestamp_seconds: number;
  end_timestamp_seconds: number;
  category: string;
  event_type: string;
  pixel_distance: number;
  bbox_delta: Record<string, number>;
  confidence_delta: number | null;
  quality_score: number | null;
  quality_note: string | null;
  summary: string;
  verification_status: VerificationStatus;
  reviewed_by: string | null;
  review_note: string | null;
  created_at: string;
  reviewed_at: string | null;
}

export interface MovementEventList {
  items: MovementEvent[];
  safety_boundary: string;
}

export interface MovementCandidateGenerationResponse {
  created_count: number;
  reused_count: number;
  skipped_count: number;
  items: MovementEvent[];
  safety_boundary: string;
}

export type MovementEvidenceObservation = Omit<VisualObservation, "evidence_uri">;

export type MovementEvidenceHistoricalRecord = Omit<HistoricalRecord, "source_reference">;

export interface MovementEventEvidenceContext {
  event: MovementEvent;
  start_observation: MovementEvidenceObservation | null;
  end_observation: MovementEvidenceObservation | null;
  historical_records: MovementEvidenceHistoricalRecord[];
  linked_alerts: AnalystAlert[];
  safety_boundary: string;
}

export interface AnalystAlert {
  id: string;
  source_id: string;
  alert_type: string;
  severity: AlertSeverity;
  status: AlertStatus;
  title: string;
  summary: string;
  evidence_resource_type: string;
  evidence_resource_id: string;
  recommended_review_step: string;
  safety_boundary: string;
  created_at: string;
  acknowledged_by: string | null;
  acknowledged_note: string | null;
  acknowledged_at: string | null;
  resolved_at: string | null;
}

export interface AnalystAnnotation {
  id: string;
  observation_id: string;
  analyst_name: string;
  note: string;
  created_at: string;
}

export interface HistoricalRecord {
  id: string;
  title: string;
  description: string;
  category: string;
  synthetic_location: string | null;
  source_reference: string | null;
  confidence: number;
  verification_status: VerificationStatus;
  occurred_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface IntelligenceReportEvidence {
  kind: "observation" | "historical_record" | "annotation";
  id: string;
  label: string;
  reference: string | null;
}

export interface IntelligenceReport {
  id: string;
  source_id: string;
  title: string;
  summary: string;
  observed_facts: string;
  historical_context: string;
  review_flags: string;
  uncertainty_notes: string;
  evidence: IntelligenceReportEvidence[];
  generation_method: string;
  observation_count: number;
  verified_observation_count: number;
  historical_record_count: number;
  created_at: string;
}

export type AgentDraftStatus = "draft" | "needs_revision" | "approved" | "rejected";
export type AgentDraftReviewStatus = "pending" | "approved" | "rejected" | "needs_revision";

export interface AgentEvidenceItem {
  kind: string;
  id: string;
  label: string;
  text: string;
  reference: string | null;
}

export interface AgentCitation {
  claim: string;
  evidence_ids: string[];
}

export interface AgentAnalysisDraft {
  id: string;
  source_id: string;
  base_report_id: string | null;
  prompt_version: string;
  model_name: string;
  status: AgentDraftStatus;
  draft_summary: string;
  draft_analysis: string;
  observed_facts: string;
  historical_context: string;
  uncertainty_notes: string;
  citations: AgentCitation[];
  unsupported_claims: string[];
  evidence: AgentEvidenceItem[];
  review_status: AgentDraftReviewStatus;
  reviewed_by: string | null;
  review_note: string | null;
  created_at: string;
  reviewed_at: string | null;
}

export type OperatorResponseStatus = "answered" | "refused" | "needs_review";
export type OperatorRequestCategory =
  | "situation_explanation"
  | "evidence_review"
  | "review_steps"
  | "response_options"
  | "disallowed_operational_request";

export interface OperatorAssistantResponse {
  id: string;
  source_id: string;
  question: string;
  status: OperatorResponseStatus;
  request_category: OperatorRequestCategory;
  model_name: string;
  answer: string;
  recommended_review_steps: string[];
  response_options: string[];
  uncertainty_notes: string[];
  refusal_reason: string | null;
  citations: AgentCitation[];
  evidence: AgentEvidenceItem[];
  created_at: string;
}

export interface EvidencePackageExport {
  export_version: string;
  interaction: OperatorAssistantResponse;
  audit_events: AuditEvent[];
  safety_boundary: string[];
  generated_at: string;
}

export interface AuditEvent {
  id: string;
  actor: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  source_id: string | null;
  details: Record<string, string | number | boolean | null>;
  created_at: string;
}

export interface MetricCount {
  name: string;
  count: number;
}

export interface SystemMetricsOverview {
  source_count: number;
  frame_count: number;
  observation_count: number;
  verified_observation_count: number;
  rejected_observation_count: number;
  needs_review_observation_count: number;
  report_count: number;
  agent_draft_count: number;
  operator_interaction_count: number;
  operator_refusal_count: number;
  audit_event_count: number;
  alert_count: number;
  open_alert_count: number;
  source_statuses: MetricCount[];
  observation_categories: MetricCount[];
  verification_statuses: MetricCount[];
  operator_request_categories: MetricCount[];
  readiness_warnings: string[];
}

export type ProcessingJobStatus = "queued" | "running" | "completed" | "error";

export interface ProcessingJob {
  id: string;
  job_type: string;
  status: ProcessingJobStatus;
  source_id: string | null;
  resource_type: string | null;
  resource_id: string | null;
  progress_current: number;
  progress_total: number;
  message: string | null;
  error: string | null;
  metadata: Record<string, string | number | boolean | null>;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${apiBaseUrl}${path}`, {
    headers: { "Content-Type": "application/json", ...init?.headers },
    ...init,
  });

  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const detail = Array.isArray(payload?.detail)
      ? payload.detail.join(" ")
      : typeof payload?.detail === "string"
        ? payload.detail
        : response.statusText;
    throw new Error(detail);
  }

  return response.json() as Promise<T>;
}

export async function listVideoSources(): Promise<VideoSource[]> {
  const response = await request<{ items: VideoSource[] }>("/api/video-sources");
  return response.items;
}

export async function createVideoSource(payload: VideoSourceCreate): Promise<VideoSource> {
  return request<VideoSource>("/api/video-sources", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function getRtspRuntimePreview(): Promise<RtspRuntimePreviewResponse> {
  return request<RtspRuntimePreviewResponse>("/api/runtime/rtsp-sources/preview");
}

export async function importRtspRuntimeSources(): Promise<RtspRuntimeImportResponse> {
  return request<RtspRuntimeImportResponse>("/api/runtime/rtsp-sources/import", {
    method: "POST",
  });
}

export async function startVideoSource(sourceId: string): Promise<VideoSource> {
  const response = await request<{ source: VideoSource; message: string }>(
    `/api/video-sources/${sourceId}/start`,
    { method: "POST" },
  );
  return response.source;
}

export async function stopVideoSource(sourceId: string): Promise<VideoSource> {
  const response = await request<{ source: VideoSource; message: string }>(
    `/api/video-sources/${sourceId}/stop`,
    { method: "POST" },
  );
  return response.source;
}

export async function getMultiFeedHealth(): Promise<MultiFeedHealthResponse> {
  return request<MultiFeedHealthResponse>("/api/video-sources/multi-feed/health");
}

export async function startMultiFeedSources(sourceIds: string[]): Promise<MultiFeedActionResponse> {
  return request<MultiFeedActionResponse>("/api/video-sources/multi-feed/start", {
    method: "POST",
    body: JSON.stringify({ source_ids: sourceIds }),
  });
}

export async function stopMultiFeedSources(sourceIds: string[]): Promise<MultiFeedActionResponse> {
  return request<MultiFeedActionResponse>("/api/video-sources/multi-feed/stop", {
    method: "POST",
    body: JSON.stringify({ source_ids: sourceIds }),
  });
}

export async function getLatestVideoFrame(sourceId: string): Promise<VideoFrame> {
  return request<VideoFrame>(`/api/video-sources/${sourceId}/frames/latest`);
}

export function getVideoFrameImageUrl(sourceId: string, frameId: string): string {
  return `${apiBaseUrl}/api/video-sources/${encodeURIComponent(sourceId)}/frames/${encodeURIComponent(
    frameId,
  )}/image`;
}

export async function startDetectionRun(
  sourceId: string,
  detectorName: DetectorName = "baseline_cv",
): Promise<DetectionRun> {
  const response = await request<{ run: DetectionRun; message: string }>(
    `/api/video-sources/${sourceId}/detections/runs`,
    {
      method: "POST",
      body: JSON.stringify({ detector_name: detectorName, confidence_threshold: 0.35 }),
    },
  );
  return response.run;
}

export async function getObservationSummary(sourceId: string): Promise<ObservationSummary> {
  return request<ObservationSummary>(`/api/video-sources/${sourceId}/detections/summary`);
}

export async function getDetectionEvaluationReport(
  sourceId: string,
): Promise<DetectionEvaluationReport> {
  return request<DetectionEvaluationReport>(
    `/api/video-sources/${encodeURIComponent(sourceId)}/detections/evaluation-report`,
  );
}

export async function listObservations(sourceId: string, limit = 25): Promise<VisualObservation[]> {
  const response = await request<{ items: VisualObservation[] }>(
    `/api/video-sources/${sourceId}/detections/observations?limit=${limit}`,
  );
  return response.items;
}

export async function updateObservationVerification(
  observationId: string,
  verificationStatus: VerificationStatus,
): Promise<VisualObservation> {
  return request<VisualObservation>(`/api/observations/${observationId}`, {
    method: "PATCH",
    body: JSON.stringify({ verification_status: verificationStatus }),
  });
}

export async function createAnnotation(
  observationId: string,
  analystName: string,
  note: string,
): Promise<AnalystAnnotation> {
  return request<AnalystAnnotation>(`/api/observations/${observationId}/annotations`, {
    method: "POST",
    body: JSON.stringify({ analyst_name: analystName, note }),
  });
}

export async function listMovementEvents(
  sourceId: string,
  lookbackMinutes = 30,
): Promise<MovementEventList> {
  return request<MovementEventList>(
    `/api/video-sources/${sourceId}/tracking/events?lookback_minutes=${lookbackMinutes}`,
  );
}

export async function generateMovementCandidates(
  sourceId: string,
  lookbackMinutes = 30,
): Promise<MovementCandidateGenerationResponse> {
  return request<MovementCandidateGenerationResponse>(
    `/api/video-sources/${sourceId}/tracking/events/generate`,
    {
      method: "POST",
      body: JSON.stringify({ lookback_minutes: lookbackMinutes }),
    },
  );
}

export async function reviewMovementEvent(
  sourceId: string,
  eventId: string,
  verificationStatus: VerificationStatus,
  note?: string,
): Promise<MovementEvent> {
  const response = await request<{ event: MovementEvent; message: string }>(
    `/api/video-sources/${sourceId}/tracking/events/${eventId}/review`,
    {
      method: "PATCH",
      body: JSON.stringify({
        verification_status: verificationStatus,
        analyst_name: "Analyst",
        note: note?.trim() || null,
      }),
    },
  );
  return response.event;
}

export async function getMovementEventEvidenceContext(
  sourceId: string,
  eventId: string,
): Promise<MovementEventEvidenceContext> {
  return request<MovementEventEvidenceContext>(
    `/api/video-sources/${sourceId}/tracking/events/${eventId}/evidence-context`,
  );
}

export async function listAnalystAlerts(sourceId?: string, status?: AlertStatus): Promise<AnalystAlert[]> {
  const params = new URLSearchParams();
  if (sourceId) {
    params.set("source_id", sourceId);
  }
  if (status) {
    params.set("status", status);
  }
  const query = params.toString() ? `?${params.toString()}` : "";
  const response = await request<{ items: AnalystAlert[] }>(`/api/alerts${query}`);
  return response.items;
}

export async function createMovementAlert(
  sourceId: string,
  eventId: string,
  severity: AlertSeverity,
  note?: string,
): Promise<AnalystAlert> {
  const response = await request<{ alert: AnalystAlert; message: string }>(
    `/api/alerts/movement-events/${sourceId}/${eventId}`,
    {
      method: "POST",
      body: JSON.stringify({
        severity,
        analyst_name: "Analyst",
        note: note?.trim() || null,
      }),
    },
  );
  return response.alert;
}

export async function updateAnalystAlertStatus(
  alertId: string,
  status: AlertStatus,
  note?: string,
): Promise<AnalystAlert> {
  const response = await request<{ alert: AnalystAlert; message: string }>(`/api/alerts/${alertId}`, {
    method: "PATCH",
    body: JSON.stringify({
      status,
      analyst_name: "Analyst",
      note: note?.trim() || null,
    }),
  });
  return response.alert;
}

export async function getHistoricalContext(
  observationId: string,
): Promise<{ observation: VisualObservation; historical_records: HistoricalRecord[] }> {
  return request<{ observation: VisualObservation; historical_records: HistoricalRecord[] }>(
    `/api/observations/${observationId}/historical-context`,
  );
}

export async function createHistoricalRecord(payload: {
  title: string;
  description: string;
  category: string;
  synthetic_location?: string | null;
  source_reference?: string | null;
  confidence?: number;
  verification_status?: VerificationStatus;
}): Promise<HistoricalRecord> {
  return request<HistoricalRecord>("/api/historical-records", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function generateIntelligenceReport(payload: {
  source_id: string;
  include_unverified?: boolean;
  max_observations?: number;
  max_historical_records?: number;
}): Promise<IntelligenceReport> {
  return request<IntelligenceReport>("/api/reports/generate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function listIntelligenceReports(sourceId?: string): Promise<IntelligenceReport[]> {
  const query = sourceId ? `?source_id=${encodeURIComponent(sourceId)}` : "";
  const response = await request<{ items: IntelligenceReport[] }>(`/api/reports${query}`);
  return response.items;
}

export async function generateAgentDraft(payload: {
  source_id: string;
  base_report_id?: string | null;
  include_unverified?: boolean;
  max_observations?: number;
  max_historical_records?: number;
}): Promise<AgentAnalysisDraft> {
  return request<AgentAnalysisDraft>("/api/agent/drafts", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function listAgentDrafts(sourceId?: string): Promise<AgentAnalysisDraft[]> {
  const query = sourceId ? `?source_id=${encodeURIComponent(sourceId)}` : "";
  const response = await request<{ items: AgentAnalysisDraft[] }>(`/api/agent/drafts${query}`);
  return response.items;
}

export async function reviewAgentDraft(
  draftId: string,
  payload: {
    review_status: AgentDraftReviewStatus;
    reviewed_by: string;
    review_note?: string | null;
  },
): Promise<AgentAnalysisDraft> {
  return request<AgentAnalysisDraft>(`/api/agent/drafts/${draftId}/review`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function askOperatorAssistant(payload: {
  source_id: string;
  question: string;
  include_unverified?: boolean;
  lookback_minutes?: number | null;
  max_observations?: number;
  max_historical_records?: number;
  max_reports?: number;
  max_drafts?: number;
  max_movement_events?: number;
  max_alerts?: number;
  alert_status?: "open" | "acknowledged" | "resolved" | null;
}): Promise<OperatorAssistantResponse> {
  return request<OperatorAssistantResponse>("/api/operator/query", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function listOperatorInteractions(
  sourceId?: string,
): Promise<OperatorAssistantResponse[]> {
  const query = sourceId ? `?source_id=${encodeURIComponent(sourceId)}` : "";
  const response = await request<{ items: OperatorAssistantResponse[] }>(
    `/api/operator/queries${query}`,
  );
  return response.items;
}

export async function exportOperatorEvidencePackage(
  interactionId: string,
): Promise<EvidencePackageExport> {
  return request<EvidencePackageExport>(
    `/api/operator/queries/${interactionId}/evidence-package`,
  );
}

export async function listAuditEvents(filters: {
  sourceId?: string;
  action?: string;
  resourceType?: string;
  resourceId?: string;
} = {}): Promise<AuditEvent[]> {
  const params = new URLSearchParams();
  if (filters.sourceId) {
    params.set("source_id", filters.sourceId);
  }
  if (filters.action) {
    params.set("action", filters.action);
  }
  if (filters.resourceType) {
    params.set("resource_type", filters.resourceType);
  }
  if (filters.resourceId) {
    params.set("resource_id", filters.resourceId);
  }
  const query = params.toString() ? `?${params.toString()}` : "";
  const response = await request<{ items: AuditEvent[] }>(`/api/audit/events${query}`);
  return response.items;
}

export async function getSystemMetricsOverview(): Promise<SystemMetricsOverview> {
  return request<SystemMetricsOverview>("/api/metrics/overview");
}

export async function listProcessingJobs(sourceId?: string): Promise<ProcessingJob[]> {
  const query = sourceId ? `?source_id=${encodeURIComponent(sourceId)}` : "";
  const response = await request<{ items: ProcessingJob[] }>(`/api/jobs${query}`);
  return response.items;
}

