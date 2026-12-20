# Maven / RavenClaw Drone Intelligence MVP

Maven is a local-first drone-intelligence analyst dashboard for evidence review. It ingests safe video sources or private RTSP feeds, extracts frames, runs bounded detection/tracking workflows, stores structured evidence, supports human verification, generates review-only reports and drafts, and lets an operator ask temporal evidence questions over persisted records.

This prototype is for simulated, synthetic, or public data only. It is designed for evidence-grounded analyst assistance and human review, not operational targeting or autonomous decision-making.

## Current MVP Outlook

The current implementation is a validated MVP for a multi-drone analyst workflow:

- **3-5 RTSP feed readiness** through private runtime source preview/import and analyst-controlled multi-feed start/stop.
- **Live feed dashboard** with source health, latest-frame state, stale/offline diagnostics, and redacted operator-facing details.
- **24-hour local rolling evidence storage** for extracted frame files and frame metadata cleanup.
- **Detection and tracking evidence** using safe internal categories and movement candidates.
- **Human verification workflow** for observations, annotations, historical records, and audit trails.
- **Temporal analyst questions** over movement candidates, alerts, observations, reports, drafts, and historical metadata.
- **Evidence-bounded alerts** for triage and review, not operational direction.
- **Local/private assistant path** with deterministic defaults and optional local model adapters that receive only structured evidence JSON.
- **Privacy hardening** so assistant, report, draft, and evidence-package outputs do not expose raw RTSP URLs, source tokens, private frame paths, or raw historical source references.
- **Safety gates** that scan for refusal-bounded wording and block operational targeting/engagement language.

## System Boundary

Allowed use:

- reviewing stored evidence,
- summarizing observations,
- tracking verification status,
- asking evidence-bounded temporal questions,
- exporting structured audit packages,
- running academic or local demonstration workflows.

Out-of-bound use:

- requests outside analyst evidence review,
- requests for field direction or real-world action,
- unsupported intent claims from observations,
- exposing RTSP credentials, private paths, tokens, or raw source references.

## Repository Layout

```text
backend/                 FastAPI backend, services, schemas, tests, migrations
frontend/                React + TypeScript analyst dashboard
infra/                   Local PostgreSQL initialization
scripts/                 Safety, readiness, smoke, and evidence-matrix checks
tools/                   Dataset/sample-video helper tools
data/                    Local ignored evidence, samples, datasets, frames, weights
docker-compose.yml       Development stack
docker-compose.prod.yml  Production-like local stack
```

## Main Components

### Backend API

The backend is a FastAPI service in `backend/app`.

Important API modules:

- `api/video_sources.py` - source registration, frame extraction, latest frames, multi-feed operations, and source health.
- `api/runtime.py` - private RTSP runtime preview/import from `RTSP_SOURCES_JSON`.
- `api/detections.py` - detector execution and detector evaluation reports.
- `api/analysis.py` - observation verification, analyst annotations, and historical records.
- `api/tracking.py` - tracked objects and movement-candidate evidence.
- `api/alerts.py` - analyst alert creation, acknowledgement, resolution, and filtering.
- `api/reports.py` - evidence-grounded report generation and retrieval.
- `api/agent.py` - AI draft generation and analyst review of drafts.
- `api/operator.py` - operator question answering and evidence-package export.
- `api/audit.py` - audit-event retrieval.
- `api/metrics.py` - readiness and evaluation metrics.
- `api/jobs.py` - processing-job status and filtering.
- `api/maintenance.py` - protected retention cleanup.
- `api/health.py` - liveness/readiness/health endpoints.

### Backend Services

Important service modules:

- `video_repository.py` - video source persistence and source response shaping.
- `frame_extractor.py` - file/RTSP frame capture and frame metadata persistence.
- `retention_cleanup.py` and `retention_worker.py` - rolling frame retention and cleanup jobs.
- `baseline_detector.py` - deterministic safe baseline detector.
- `yolo_detector.py` - optional local YOLO detector adapter.
- `detection_repository.py` - detection-run and visual-observation persistence.
- `tracking_repository.py` - tracked-object and movement-event persistence.
- `analysis_repository.py` - analyst verification, annotations, and historical records.
- `alert_repository.py` - evidence-linked analyst alerts.
- `report_repository.py` and `report_safety.py` - deterministic evidence-grounded reports and safety checks.
- `agent_context_builder.py`, `intelligence_agent.py`, and `llm_client.py` - bounded AI draft packets and model-provider integration.
- `operator_assistant.py` and `operator_policy.py` - operator query answering, refusals, local model guardrails, and evidence-package exports.
- `audit_repository.py` - auditable event persistence.
- `metrics_service.py` - readiness and evaluation summaries.
- `job_repository.py` - processing-job tracking.
- `rtsp_runtime_config.py` - private RTSP runtime source validation and redaction.

### Database and Persistence

The application uses PostgreSQL with the pgvector/PostGIS-ready image in Docker. SQLAlchemy models live in `backend/app/models.py`; API contracts live in `backend/app/schemas.py`; migrations live in `backend/alembic/versions`.

Persisted evidence includes video sources, video frames, detection runs, visual observations, analyst annotations, historical records, tracked objects, movement events, analyst alerts, intelligence reports, AI draft reports, operator interactions, audit events, and processing jobs.

Frame files and local datasets are stored under ignored `data/` paths and should not be committed.

### Frontend Dashboard

The frontend is a React + TypeScript dashboard in `frontend/src`.

Major panels:

- `LiveFeedGrid.tsx` - live/latest-frame grid.
- `SourceRegistrationForm.tsx` and `VideoSourceTable.tsx` - source registration, source state, frame extraction, and health.
- `RtspRuntimePanel.tsx` - private RTSP source preview/import.
- `DetectionSummaryPanel.tsx` and `DetectorEvaluationPanel.tsx` - detector runs and detector-quality summaries.
- `AnalystReviewPanel.tsx` - verification, annotations, and historical context.
- `MovementEventsPanel.tsx` - movement-candidate review.
- `AnalystAlertsPanel.tsx` - alert triage and resolution.
- `ReportPanel.tsx` - evidence-grounded reports.
- `AgentDraftPanel.tsx` - AI draft generation/review.
- `OperatorAssistantPanel.tsx` - evidence-bounded operator questions and temporal presets.
- `AuditTrailPanel.tsx` - audit history and evidence-package export.
- `SystemMetricsPanel.tsx` - readiness and evaluation metrics.
- `ProcessingJobsPanel.tsx` - job state and workflow progress.

### Infrastructure

- `docker-compose.yml` runs the development stack: PostgreSQL, Redis, backend, and Vite frontend.
- `docker-compose.prod.yml` runs a production-like local stack: PostgreSQL, Redis, backend runtime image, Nginx-served frontend, migration profile, and retention-worker profile.
- `infra/postgres/init.sql` initializes PostgreSQL extensions.
- `backend/.env.example`, `backend/.env.production.example`, and `frontend/.env.example` document runtime configuration.

## Phase History

### Phase 0 - Local foundation

- FastAPI backend skeleton.
- PostgreSQL service with PostGIS and pgvector-ready image.
- Redis service for later async processing.
- React + TypeScript dashboard shell.
- Backend health endpoint.
- Frontend health check against backend.
- Docker Compose local development stack.

### Phase 1 - Video source and frame extraction

- Register local simulated/public video files as sources.
- Start and stop frame extraction.
- Persist video-source metadata and extracted frame metadata.
- Store extracted JPEG frames under `data/frames`.
- Display source status and frame counts in the dashboard.
- Use `data/source_catalog.json` and `tools/download_sample_videos.py` for safe academic sample footage.

### Phase 2 - Baseline detection and observations

- Run a deterministic baseline computer-vision detector over extracted frames.
- Persist detector runs and evidence-linked visual observations.
- Map detections to non-targeting internal categories: `vehicle_like`, `person_like`, and `unknown_object`.
- Keep detections `unverified` until human analyst review.
- Display source-level visual-observation summaries.
- Provide detector evaluation reports without claiming ground-truth accuracy.

### Phase 3 - Dataset QA and optional YOLO integration

- Inspect and clean YOLO-style datasets into ignored derivative datasets.
- Filter malformed labels, out-of-range classes, non-normalized boxes, and zero-area boxes.
- Select `baseline_cv` or optional `yolo` detector in the dashboard.
- Run YOLO only when a local model path is explicitly configured.
- Map AMAD classes into safe internal categories.
- Surface missing dependency/model configuration as explicit detector-run errors.

### Phase 4 - Analyst review and historical context

- Store analyst annotations linked to visual observations.
- Update observation verification status as `unverified`, `needs_review`, `verified`, or `rejected`.
- Store historical records with synthetic location, source reference, timestamp, confidence, and verification status.
- Retrieve historical context by matching explicit safe observation categories.
- Display verification controls, annotations, historical records, and evidence context.
- Keep retrieval evidence-grounded and non-operational.

### Phase 4B - Tracking and movement evidence

- Persist tracked objects and movement candidates.
- Link movement events to source timelines and observations.
- Provide movement quality metadata for analyst review.
- Keep movement evidence descriptive and subject to human verification.

### Phase 4C - Analyst alerts

- Create evidence-linked analyst alerts from persisted movement evidence.
- Filter open, acknowledged, and resolved alerts.
- Record analyst acknowledgement and resolution notes.
- Keep alerts as triage records only.

### Phase 5 - Evidence-grounded reports

- Generate persisted intelligence-assistance reports from observations, annotations, and historical records.
- Use deterministic report generation by default.
- Separate observed facts, historical context, review flags, and uncertainty notes.
- Attach explicit evidence references.
- Support provisional inclusion of unverified observations.
- Avoid unsupported intent, targeting, engagement, or autonomous guidance.

### Phase 6 - AI draft assistant and evidence privacy hardening

- Generate optional AI-agent draft summaries from bounded evidence packets.
- Use `LLM_PROVIDER=deterministic_mock` by default for local testing without external model calls.
- Validate draft JSON shape, citations, and forbidden wording before persistence.
- Persist draft status, citations, unsupported claims, source evidence, and analyst review state.
- Let analysts approve, reject, or request revision.
- Redact raw source, observation, and historical-record references from draft/report evidence surfaces.
- Treat every draft as review-only assistance.

### Phase 7 - Operator query assistant

- Ask source-specific operator questions against stored evidence packets.
- Retrieve observations, historical records, reports, AI drafts, movement events, and alerts for a source.
- Generate evidence-grounded answers with citations, review steps, non-kinetic response options, and uncertainty notes.
- Persist operator interactions for audit.
- Refuse targeting, engagement, weapons, harm, or operational-action guidance.

### Phase 8 - Audit trail and evidence export

- Persist audit events for verification, annotations, draft reviews, assistant answers/refusals, and evidence-package exports.
- Export JSON evidence packages with citations, structured source evidence, recent audit events, safety boundaries, and timestamps.
- Filter audit events by source, action, resource type, or resource ID.
- Protect operator/audit/metrics routes with optional `API_ACCESS_TOKEN`.
- Capture `X-Analyst-Name` as the audit actor when provided.

### Phase 9 - Metrics and readiness

- Expose protected system metrics at `GET /api/metrics/overview`.
- Summarize source counts, frames, observations, verification status, reports, drafts, interactions, refusals, and audit events.
- Group observations, source statuses, verification decisions, and request categories for review.
- Generate readiness warnings for missing or incomplete evidence workflows.
- Display readiness metrics without adding operational guidance.

## Phase 10 Capabilities

- Persist processing jobs for long-running and analyst-facing workflows.
- Track extraction, detection, report generation, draft generation, assistant queries, retention cleanup, and related operations.
- Expose protected job operations at `GET /api/jobs` and `GET /api/jobs/{job_id}`.
- Return job references from source and detector workflows.
- Display recent jobs in the dashboard.

### Production hardening and field-readiness additions

- Local production smoke runner at `scripts\run_local_production_smoke.py`.
- Secret redaction in runtime checks and smoke output.
- Production Docker overlay with Nginx frontend, backend runtime, migration profile, and retention worker.
- Explicit Alembic migration flow.
- Health liveness/readiness endpoints.
- Deterministic dashboard E2E smoke.
- RTSP runtime preflight checks that validate shape without printing credentials.
- Safety-boundary, field-readiness, dataset-QA, and MVP evidence-matrix scripts.

## Quick Start: Development Stack

Copy environment examples:

```powershell
Set-Location F:\Maven
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env
```

Start the development stack:

```powershell
docker compose up --build
```

Open:

- Frontend dashboard: http://localhost:5173
- Backend API: http://localhost:8000
- Backend health: http://localhost:8000/health

## Quick Start: Production-Like Local Stack

Set private runtime secrets outside source control:

```powershell
Set-Location F:\Maven
$env:POSTGRES_PASSWORD="replace-with-a-strong-local-password"
$env:API_ACCESS_TOKEN="replace-with-at-least-32-random-characters"
docker compose -f docker-compose.prod.yml up --build
```

Open:

- Production dashboard: http://localhost:8080
- Liveness: http://localhost:8080/health/live
- Readiness: http://localhost:8080/health/ready

Protected API requests require this header:

```text
X-API-Key: <API_ACCESS_TOKEN>
```

Run production migrations explicitly before production-like upgrades:

### Production database migrations

```powershell
$env:POSTGRES_PASSWORD="replace-with-a-strong-local-password"
docker compose -f docker-compose.prod.yml --profile migration run --rm backend-migrate
```

Run the retention worker profile for scheduled 24-hour rolling frame retention cleanup:

```powershell
docker compose -f docker-compose.prod.yml --profile retention up -d backend-retention-worker
```

Retention cleanup records a `frame_retention_cleanup` processing job and can also be triggered through the protected `api/maintenance/retention/cleanup` endpoint for runbooks or host schedulers.

## RTSP Runtime Configuration

Keep real RTSP stream URLs and tokens out of Git. Configure approved streams only through private runtime environment data:

```powershell
$env:RTSP_SOURCES_JSON='[
  {"name":"Drone Alpha","uri":"rtsp://camera-a.example.local/live/stream?token=private-token"},
  {"name":"Drone Bravo","uri":"rtsp://camera-b.example.local/live/stream?token=private-token"},
  {"name":"Drone Charlie","uri":"rtsp://camera-c.example.local/live/stream?token=private-token"}
]'
```

Preview source shape without writing records or exposing credentials:

```powershell
curl.exe -H "X-API-Key: $env:API_ACCESS_TOKEN" http://localhost:8000/api/runtime/rtsp-sources/preview
```

Import private runtime sources after preview is clean:

```powershell
curl.exe -X POST -H "X-API-Key: $env:API_ACCESS_TOKEN" http://localhost:8000/api/runtime/rtsp-sources/import
```

Then use the dashboard **Start visible feeds** and **Stop running feeds** controls. The same bounded workflow is available through API calls:

```powershell
curl.exe -X POST -H "Content-Type: application/json" -d '{"source_ids":["source-id-1","source-id-2","source-id-3"]}' http://localhost:8000/api/video-sources/multi-feed/start
curl.exe http://localhost:8000/api/video-sources/multi-feed/health
curl.exe -X POST -H "Content-Type: application/json" -d '{"source_ids":["source-id-1","source-id-2","source-id-3"]}' http://localhost:8000/api/video-sources/multi-feed/stop
```

The workflow starts and stops capture for analyst-selected records only, returns per-source results, and stays limited to evidence review.

## Typical Analyst Workflow

1. Register local sample videos or import private RTSP sources.
2. Start frame extraction or visible feeds.
3. Confirm latest frames and source health.
4. Run baseline detection or optional local YOLO.
5. Review observations and set verification status.
6. Add analyst annotations and synthetic historical records.
7. Review movement candidates and quality metadata.
8. Create or triage evidence-linked alerts.
9. Generate evidence-grounded reports.
10. Generate optional AI drafts and approve/reject/request revision.
11. Ask operator questions, including temporal questions such as recent movement candidates.
12. Export evidence packages with recent source audit events and inspect the audit trail.
13. Check readiness metrics and processing jobs.

## Temporal Operator Questions

Use the dashboard's 30-minute movement preset or call `POST /api/operator/query` with fields such as:

```json
{
  "source_id": "source-id",
  "question": "What changed in the last 30 minutes?",
  "lookback_minutes": 30,
  "max_movement_events": 10,
  "max_alerts": 10,
  "alert_status": "open"
}
```

Answers are bounded to structured evidence and cite stored records. The assistant refuses targeting, engagement, weapon, harm, or operational-action requests.

## Local Model and AI Drafting Options

Defaults are deterministic and local-test friendly:

- `LLM_PROVIDER=deterministic_mock` for AI drafts.
- `OPERATOR_ASSISTANT_BACKEND=deterministic_mock` for operator answers.

AI drafting can be blocked with:

```text
LLM_PROVIDER=disabled
```

Optional operator-assistant local model adapters can use `ollama` or `llama_cpp`, but model URLs are restricted to `http://localhost`, `127.0.0.1`, or `::1`. Local model responses must return strict JSON citations to known evidence IDs. Unknown or uncited responses fail closed instead of being persisted.

## Safe Sample Videos

List approved academic sample sources:

```powershell
Set-Location F:\Maven
& .\.venv\Scripts\python.exe tools\download_sample_videos.py --list
```

Download the default UCF aerial sample into `data/sample_videos`:

```powershell
& .\.venv\Scripts\python.exe tools\download_sample_videos.py
```

Register this dashboard path after download:

```text
sample_videos/ucf_aerial/actions1.mpg
```

After frame extraction completes, run **Detect** from the dashboard. The baseline detector is for integration testing and analyst workflow validation only.

## AMAD Dataset and Optional YOLO

The AMAD dataset from `InvictusRex/Drone-Based-Reconnaissance-of-Military-Assets` is recorded in `data/source_catalog.json` for local academic use after license/provenance clearance.

Recommended local location:

```text
data/external/amad/augmented-downsampled
```

Inspect a YOLO dataset:

```powershell
& .\.venv\Scripts\python.exe tools\inspect_yolo_dataset.py "data\external\amad\augmented-downsampled\extracted\Augmented Downsampled Dataset"
```

Create a cleaned derivative dataset:

```powershell
& .\.venv\Scripts\python.exe tools\clean_yolo_dataset.py `
  "data\external\amad\augmented-downsampled\extracted\Augmented Downsampled Dataset" `
  "data\external\amad\augmented-downsampled\cleaned\Augmented Downsampled Dataset" `
  --image-mode hardlink
```

Optional YOLO detection is disabled until a local model file is configured:

1. Confirm model-weight license/provenance for local academic use.
2. Install optional YOLO dependencies only if needed:

   ```powershell
   & .\.venv\Scripts\python.exe -m pip install ultralytics
   ```

3. Set `YOLO_MODEL_PATH` in `backend\.env` to a local `.pt` file under ignored `data/` or another approved local folder.
4. Restart the backend and choose **YOLO (optional model)** in the dashboard detector selector.

If `YOLO_MODEL_PATH` is missing, invalid, or `ultralytics` is unavailable, the detector run is marked `error` with a clear message. Baseline detection remains the default.

Do not commit extracted datasets, media, model weights, labels, split archives, or derived training artifacts.

## Smoke Tests and Validation Gates

Run the preflight-only production smoke before using real streams on a shared workstation:

```powershell
Set-Location F:\Maven
& .\.venv\Scripts\python.exe scripts\run_local_production_smoke.py --preflight-only
```

Run the full local production smoke:

### Full local production smoke sequence

```powershell
$env:POSTGRES_PASSWORD="replace-with-a-strong-local-password"
$env:API_ACCESS_TOKEN="replace-with-at-least-32-random-characters"
& .\.venv\Scripts\python.exe scripts\run_local_production_smoke.py
```

Run compact verification gates before merging significant work:

```powershell
& .\.venv\Scripts\python.exe scripts\check_dataset_qa.py --root .
& .\.venv\Scripts\python.exe scripts\check_safety_boundary.py --root .
& .\.venv\Scripts\python.exe scripts\check_mvp_evidence_matrix.py --root .
& .\.venv\Scripts\python.exe scripts\check_field_readiness.py --root .
```

Useful targeted test commands:

```powershell
Set-Location F:\Maven\backend
& F:\Maven\.venv\Scripts\python.exe -m pytest
```

Frontend checks:

```powershell
Set-Location F:\Maven\frontend
npm run lint
npm run build
npm run test:e2e
```

## Deployment Guidance

Prefer local workstation, on-prem server, or private VM deployment near the video sources. Replit or public hosted environments are suitable only for UI/mock demonstrations, not private RTSP feeds or evidence storage.

Before real deployment:

- run local preflight and full smoke,
- verify Docker volume capacity for 24-hour frame retention,
- configure private secrets outside Git,
- run migrations explicitly,
- confirm RTSP reachability from the host,
- validate with 3-5 streams under realistic load,
- review safety/privacy boundaries with a human owner.

## Privacy and Secret Handling

- Keep `RTSP_SOURCES_JSON`, API tokens, database passwords, model paths, and camera URLs out of Git.
- Do not paste RTSP URLs, query tokens, private filesystem paths, or raw evidence source references into issues, commits, logs, or analyst summaries.
- Store private frame files, sample videos, datasets, and model weights under ignored local paths such as `data/`.
- Use structured references such as `source:<id>`, `observation:<id>`, `historical_record:<id>`, `movement_event:<id>`, and `analyst_alert:<id>` in exported evidence.

The local retention policy is a 24h evidence-storage boundary by default.

## Final Safety Reminder

Maven/RavenClaw is an evidence-review and analyst-assistance MVP. All outputs require human review. The system must remain non-targeting, non-engagement, privacy-preserving, and bounded to structured evidence.
