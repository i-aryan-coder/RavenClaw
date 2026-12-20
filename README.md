# AI Drone Intelligence Academic Prototype

Phase 0 establishes the local development foundation for an academic, simulated-data prototype. It does not connect to operational systems, control drones, recommend attack decisions, or automate use of force.

## Current Phase 0 Capabilities

- FastAPI backend skeleton.
- PostgreSQL service with PostGIS and pgvector-ready image.
- Redis service for later async processing.
- React + TypeScript dashboard shell.
- Backend health endpoint.
- Frontend health check against the backend.
- Docker Compose local development stack.

## Phase 1 Capabilities

- Register local simulated/public video files as video sources.
- Start and stop frame extraction.
- Persist video source metadata and extracted frame metadata.
- Store extracted JPEG frames under `data/frames`.
- View source status and frame counts in the dashboard.
- Use `data/source_catalog.json` plus `tools/download_sample_videos.py` for safe academic sample footage.

## Phase 2 Capabilities

- Run a safe baseline computer-vision detector over extracted frames.
- Persist detector runs and evidence-linked visual observations.
- Map detections to non-targeting internal categories: `vehicle_like`, `person_like`, and
  `unknown_object`.
- Keep every detection marked `unverified` for human analyst review.
- Display source-level visual observation summaries in the dashboard.
- Preserve a stable service/API boundary for later YOLO or other detector backends.
- Provide a backend detector evaluation report that summarizes run status, observation categories,
  confidence bands, and human verification coverage without claiming ground-truth accuracy.

## Phase 3 Capabilities

- Clean YOLO datasets into a separate derivative dataset without modifying raw source data.
- Filter malformed labels, out-of-range classes, non-normalized boxes, and zero-area boxes.
- Select either the deterministic `baseline_cv` detector or optional `yolo` detector in the
  dashboard.
- Run YOLO only when an explicitly configured local model path is available.
- Map AMAD classes into the same non-targeting internal categories used by the baseline detector.
- Surface missing dependency/model configuration as explicit detector-run errors.

## Phase 4 Capabilities

- Store analyst annotations linked to specific visual observations.
- Update observation verification status as `unverified`, `needs_review`, `verified`, or `rejected`.
- Store historical intelligence records with synthetic location, source reference, timestamp,
  confidence, and verification status.
- Retrieve historical context by matching only explicit safe observation categories.
- Display analyst review controls, annotation entry, historical-record entry, and evidence context in
  the dashboard.
- Keep historical retrieval evidence-grounded: the system returns records that match stored metadata;
  it does not infer unsupported conclusions or recommend operational action.

## Phase 5 Capabilities

- Generate persisted intelligence-assistance reports from stored observations, analyst annotations,
  and historical records.
- Keep report generation deterministic by default with `generation_method=deterministic_v1`.
- Separate report sections into observed facts, historical context, review flags, and uncertainty
  notes.
- Attach explicit evidence references for observations, historical records, and analyst annotations.
- Allow analysts to include unverified observations only as provisional evidence.
- Avoid unsupported intent claims, targeting recommendations, engagement decisions, or autonomous
  operational guidance.

## Phase 6 Capabilities

- Generate optional AI-agent draft summaries from a bounded evidence packet.
- Keep the default provider as `LLM_PROVIDER=deterministic_mock` for local testing without external
  model calls.
- Validate generated drafts for strict JSON structure, citations to known evidence IDs, and forbidden
  operational wording before persistence.
- Persist draft status, citations, unsupported claims, source evidence, and analyst review state.
- Let analysts approve, reject, or request revision from the dashboard.
- Treat every draft as a review-only aid; the system does not infer hostile intent, select targets,
  recommend engagement, or automate operational decisions.

## Phase 7 Capabilities

- Ask source-specific operator questions against the stored evidence packet.
- Retrieve observations, historical records, reports, and AI drafts for a selected source.
- Generate evidence-grounded answers with citations, review steps, non-kinetic response options,
  and uncertainty notes.
- Persist every operator interaction for audit and later review.
- Conservatively refuse requests involving targeting, engagement, weapons, harm, or operational
  action guidance.
- Keep responses limited to analyst review support; every conclusion remains subject to human
  verification.

## Phase 8 Capabilities

- Persist audit events for observation verification, analyst annotations, AI-draft reviews,
  operator assistant answers/refusals, and evidence-package exports.
- Export a JSON evidence package for each operator assistant interaction, including citations,
  source evidence, recent source audit events, safety boundaries, and generation timestamp.
- View recent audit events in the dashboard, filtered by source, action, resource type, or resource ID.
- Enable optional API-key protection for operator and audit endpoints with `API_ACCESS_TOKEN`.
- Capture an optional `X-Analyst-Name` request header as the audit actor; otherwise events are
  recorded as `system`.

## Phase 9 Capabilities

- Expose protected system metrics at `GET /api/metrics/overview`.
- Summarize source counts, extracted frames, observations, verification status, reports, AI drafts,
  operator interactions, refusals, and audit events.
- Group observations, source statuses, verification decisions, and operator request categories for
  quality-assurance review.
- Generate readiness warnings when key evaluation data is missing, such as unreviewed observations,
  missing reports, or absent audit events.
- Display operational-readiness and evaluation metrics in the dashboard without introducing new
  targeting, engagement, or autonomous-action behavior.

## Phase 10 Capabilities

- Persist processing jobs for long-running and analyst-facing workflows.
- Track frame extraction, detection runs, report generation, AI draft generation, and operator
  assistant queries with status, progress, timestamps, messages, and errors.
- Expose protected job operations at `GET /api/jobs` and `GET /api/jobs/{job_id}` with optional
  source and status filters.
- Return job references from source-start and detection-run actions so the dashboard can correlate
  operator actions with backend progress.
- Display recent processing jobs in the dashboard while preserving human review, evidence grounding,
  and non-targeting safety boundaries.

## Production Smoke and Runbook Capabilities

- Provide a single local production smoke runner at `scripts\run_local_production_smoke.py`.
- Keep runtime secrets in environment variables and print only redacted secret status.
- Run production migration, production Docker stack startup, health/readiness probes, protected metrics,
  retention cleanup, and deterministic dashboard smoke from one documented command.
- Support `--preflight-only` for safe host readiness checks without starting services or requiring private
  credentials.

## Repository Layout

```text
backend/   FastAPI service
frontend/  React TypeScript dashboard
infra/     Local infrastructure configuration
```

## Local Development

Copy environment examples:

```powershell
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env
```

Start services:

```powershell
docker compose up --build
```

Useful URLs:

- Backend API: http://localhost:8000
- Backend health: http://localhost:8000/health
- Frontend: http://localhost:5173

## Production Hardening Preview

The default stack remains development-oriented. For a production-like academic deployment, copy
`backend\.env.production.example` to a private environment file and set a non-wildcard
`BACKEND_CORS_ORIGINS` plus an `API_ACCESS_TOKEN` of at least 32 characters before using
`APP_ENV=production`.

Run the production image targets with:

```powershell
$env:POSTGRES_PASSWORD="replace-with-a-strong-local-password"
$env:API_ACCESS_TOKEN="replace-with-at-least-32-random-characters"
docker compose -f docker-compose.prod.yml up --build
```

The production overlay serves the compiled React dashboard through Nginx on http://localhost:8080,
proxies `/api/*` and `/health*` to the backend, uses structured JSON backend logs, and exposes
separate liveness (`/health/live`) and readiness (`/health/ready`) endpoints for orchestration.

Before a field-readiness smoke test, confirm these local-only production settings:

1. `APP_ENV=production` is set through `backend\.env.production.example` or an equivalent private
   environment file.
2. `BACKEND_CORS_ORIGINS` names the dashboard origin explicitly; do not use `*` in production.
3. `API_ACCESS_TOKEN` is strong, private, and supplied to protected API calls as `X-API-Key`.
4. `POSTGRES_PASSWORD` is supplied outside source control before starting `docker-compose.prod.yml`.
5. `FRAME_OUTPUT_ROOT` and the `./data:/data` volume have enough local disk for 24 hours of sampled
   frames and evidence metadata.

### Private RTSP runtime source preview and import

Keep real RTSP stream URLs and tokens out of source control. Configure approved streams only through
private runtime environment data with `RTSP_SOURCES_JSON`, using placeholder-free values in your local
environment file or deployment secret store:

```powershell
$env:RTSP_SOURCES_JSON='[
  {"name":"Drone Alpha","uri":"rtsp://camera-a.example.local/live/stream?token=private-token"},
  {"name":"Drone Bravo","uri":"rtsp://camera-b.example.local/live/stream?token=private-token"},
  {"name":"Drone Charlie","uri":"rtsp://camera-c.example.local/live/stream?token=private-token"}
]'
```

Preview the configured source list without writing database records or exposing credentials:

```powershell
curl.exe -H "X-API-Key: $env:API_ACCESS_TOKEN" http://localhost:8000/api/runtime/rtsp-sources/preview
```

The preview endpoint validates the expected 3-5 RTSP sources, redacts URI credentials and query values,
and returns source names plus sanitized URI structure only.

After the preview is clean, import those private runtime sources into local `VideoSource` records:

```powershell
curl.exe -X POST -H "X-API-Key: $env:API_ACCESS_TOKEN" http://localhost:8000/api/runtime/rtsp-sources/import
```

The import is all-or-nothing: invalid preview results are rejected without partial writes. Existing sources
with the same name are updated, new names are created, and running sources must be stopped before their
connection settings can be changed. Import responses redact credentials and do not start streams automatically.

After import, use the dashboard **Start visible feeds** and **Stop running feeds** controls to run up to
five visible RTSP/WebRTC sources as one analyst-controlled evidence workflow. The backend exposes the
same bounded workflow for production smoke checks:

```powershell
curl.exe -X POST -H "Content-Type: application/json" -d '{"source_ids":["source-id-1","source-id-2","source-id-3"]}' http://localhost:8000/api/video-sources/multi-feed/start
curl.exe http://localhost:8000/api/video-sources/multi-feed/health
curl.exe -X POST -H "Content-Type: application/json" -d '{"source_ids":["source-id-1","source-id-2","source-id-3"]}' http://localhost:8000/api/video-sources/multi-feed/stop
```

The multi-feed workflow starts/stops capture only for source records selected by the analyst, reports
per-source results, and summarizes frame-recency health for evidence review. It does not direct drones,
identify targets, recommend engagement, or provide operational action guidance.

The dashboard live-feed grid and source table show redacted operator diagnostics for pending, stale,
errored, offline, and missing latest-frame evidence. Private RTSP/WebRTC stream locations stay hidden in
the operator UI; use the runtime preview endpoint for sanitized structure checks before import.

### 24-hour rolling frame retention cleanup

`RTSP_FRAME_RETENTION_HOURS` defaults to `24` and bounds local frame evidence stored under
`FRAME_OUTPUT_ROOT`. RTSP extraction prunes opportunistically during capture, and production deployments
should also run scheduled cleanup so quiet or stopped sources do not retain expired frames.

For Docker production, start the retention worker profile alongside the backend stack:

```powershell
docker compose -f docker-compose.prod.yml --profile retention up -d backend-retention-worker
```

The worker runs `python -m app.retention_worker`, records a `frame_retention_cleanup` processing job for
each pass, emits an audit event, and repeats every `RETENTION_CLEANUP_INTERVAL_SECONDS` seconds. The
same cleanup is available as a protected manual endpoint for runbooks and host schedulers such as
Windows Task Scheduler:

```powershell
curl.exe -X POST -H "X-API-Key: $env:API_ACCESS_TOKEN" -H "Content-Type: application/json" -d '{"retention_hours":24}' http://localhost:8000/api/maintenance/retention/cleanup
```

The response includes per-source removed-frame counts, deleted-file counts, missing-file counts, and the
completed job record. Cleanup removes only expired local frame files and database frame rows for privacy
and storage control; it does not modify analyst observations, alerts, reports, or operational conclusions.

### Production database migrations

Development and test startup can still create missing tables automatically for fast local iteration.
Production startup does not rely on automatic schema creation; run Alembic migrations explicitly before
starting or upgrading the production stack.

Build the backend image and apply the current schema revision:

```powershell
$env:POSTGRES_PASSWORD="replace-with-a-strong-local-password"
docker compose -f docker-compose.prod.yml --profile migration run --rm backend-migrate
```

For backup/restore discipline, take a database backup and preserve the `./data` evidence volume before
running future migrations. If a migration fails, stop the backend, restore the database and evidence
volume from the matching backup, then rerun the migration after fixing the root cause.

Full local production smoke sequence:

```powershell
$env:POSTGRES_PASSWORD="replace-with-a-strong-local-password"
$env:API_ACCESS_TOKEN="replace-with-at-least-32-random-characters"
& .\.venv\Scripts\python.exe scripts\run_local_production_smoke.py
```

The smoke runner executes the migration service, starts the production stack with the retention worker,
waits for liveness and readiness through the Nginx frontend on http://localhost:8080, calls protected
metrics and retention cleanup with `X-API-Key`, then runs the deterministic Playwright dashboard smoke.
It prints only redacted runtime secret status and never logs API tokens, database passwords, or RTSP
source JSON.

Before starting services on a shared workstation, run the preflight-only check:

```powershell
& .\.venv\Scripts\python.exe scripts\run_local_production_smoke.py --preflight-only
```

When `RTSP_SOURCES_JSON` is present, the preflight validates only the private runtime source shape:
3-5 entries, unique names, and `rtsp://` or `rtsps://` URIs with hosts. It reports configured and valid
source counts plus per-source checklist status, but it does not print RTSP URLs, hosts, query strings,
tokens, or passwords. Missing `RTSP_SOURCES_JSON` remains a `NEXT` item in preflight-only mode so shared
workstations can confirm Docker and repository readiness without camera secrets.

The equivalent manual sequence remains useful for debugging individual steps:

```powershell
docker compose -f docker-compose.prod.yml --profile migration run --rm backend-migrate
docker compose -f docker-compose.prod.yml --profile retention up --build
curl.exe http://localhost:8080/health/live
curl.exe http://localhost:8080/health/ready
curl.exe -H "X-API-Key: $env:API_ACCESS_TOKEN" http://localhost:8080/api/metrics/overview
curl.exe -X POST -H "X-API-Key: $env:API_ACCESS_TOKEN" -H "Content-Type: application/json" -d '{"retention_hours":24}' http://localhost:8080/api/maintenance/retention/cleanup
```

Run the deterministic browser smoke separately from the frontend workspace. The Playwright spec mocks
backend API responses, so it validates dashboard production-smoke UI paths without cameras, RTSP
feeds, or a running backend:

```powershell
Set-Location .\frontend
npm run test:e2e
```

Then import 3-5 approved RTSP sources from private runtime configuration, use **Start visible feeds**
to start the visible stream set, verify the dashboard source health moves from pending to healthy or
stale, use **Stop running feeds** to stop the running set, and confirm the latest-frame grid, movement
review quality metadata, evidence-bounded analyst alerts, audit trail, jobs panel, and readiness metrics
all update from stored evidence. Keep RTSP credentials in private runtime configuration only; do not
commit tokenized stream URLs. Real RTSP validation and real local-model validation remain explicit
field-readiness blockers until configured and validated in the target deployment environment.

During the full local production smoke, the RTSP runtime step previews and imports private sources,
starts up to five imported feeds, checks aggregate source health and latest-frame endpoints, prints a
per-source RTSP health checklist from redacted diagnostics, then sends a stop request for the started
feed set. The checklist reports source name, status, diagnostic state, latest-frame presence, and
operator next steps only; it does not print RTSP URLs, hosts, query strings, last-error text, or
tokens. Treat `FAIL` checklist rows as field-validation blockers until the capture worker, processing
jobs, and private stream reachability are reviewed outside dashboard output. If a latest frame is not
available yet, inspect the source health response, processing jobs, and backend capture logs; do not
copy RTSP URLs or tokens into logs, issues, commits, or analyst summaries.

## Safe Sample Videos

List approved academic sample sources:

```powershell
& .\.venv\Scripts\python.exe tools\download_sample_videos.py --list
```

Download the default UCF aerial sample into `data/sample_videos`:

```powershell
& .\.venv\Scripts\python.exe tools\download_sample_videos.py
```

Then register this source in the dashboard:

```text
sample_videos/ucf_aerial/actions1.mpg
```

After frame extraction completes, use the dashboard **Detect** action to run the Phase 2 baseline
detector. The baseline detector is intended for integration testing and analyst workflow validation;
it is not a targeting or engagement system.

For a bounded detector-quality review, use the backend evaluation report for a source:

```powershell
curl.exe http://localhost:8000/api/video-sources/source-id/detections/evaluation-report
```

The report summarizes the latest detection run, or a selected `run_id`/`detector_name`, using stored
visual observations and analyst verification status. It includes descriptive category counts,
confidence min/max/average, requested detector configuration, confidence bands, verification counts,
review coverage, low-confidence counts, and recommended analyst review steps. These metrics are
evidence-review aids only: they do not measure precision, recall, or ground-truth accuracy unless a
separate labeled validation set is introduced, and they do not infer intent, identify targets,
recommend engagement, or automate action.

Use the **Phase 4 analyst review and historical context** dashboard panel to:

1. Select a source with extracted frames.
2. Review recent observations and confidence values.
3. Mark observations as verified, rejected, or needing review.
4. Add analyst notes explaining the verification decision.
5. Add synthetic historical records for later comparison.
6. Retrieve matching historical records for an observation.

Use the **Phase 4C evidence-bounded analyst alerts** dashboard panel to create alerts from persisted
movement events, filter open/acknowledged/resolved alerts, and record analyst acknowledgement or
resolution notes. Alerts link back to stored movement evidence and are triage records for human review
only; they do not infer hostile intent, recommend engagement, or provide operational direction.

Use the **Phase 5 evidence-grounded reports** dashboard panel to generate a persisted report for a
source. The report is an analyst-assistance summary only. It cites stored evidence, flags unresolved
verification issues, and keeps uncertainty visible for human review.

Use the **Phase 6 AI draft assistant** dashboard panel to generate an evidence-bounded draft. The
default deterministic mock provider is intended for workflow validation. Configure `LLM_PROVIDER` to
`disabled` if AI drafting should be blocked, or keep `deterministic_mock` for local demonstration and
tests.

Use the **Phase 7 operator query assistant** dashboard panel to ask evidence-review questions about a
selected source. The assistant can summarize available evidence, cite supporting records, recommend
review steps, and suggest non-kinetic response options such as collecting more evidence or requesting
another analyst review. It refuses targeting, engagement, weapon, or harm-related requests.

For temporal analyst questions, use the dashboard's 30-minute movement preset or send
`lookback_minutes`, `max_movement_events`, `max_alerts`, and optional `alert_status` to
`POST /api/operator/query`. The assistant then includes movement candidates and linked analyst alerts
as structured evidence, bounded to the source timeline window when requested. These answers remain
evidence triage for human review only and do not infer intent or recommend operational action.

The operator assistant is deterministic by default with
`OPERATOR_ASSISTANT_BACKEND=deterministic_mock`; this makes no model calls and uses only persisted
source evidence, movement candidates, analyst alerts, reports, drafts, and historical metadata.
Optional local model adapters can be
enabled with `OPERATOR_ASSISTANT_BACKEND=ollama` or `llama_cpp`, but they are restricted to
`http://localhost`, `127.0.0.1`, or `::1` URLs, require `OPERATOR_ASSISTANT_LOCAL_MODEL_NAME`, and
receive only structured evidence JSON. Local model responses must return strict JSON citations to
known evidence IDs; uncited or unknown-citation responses fail closed instead of being persisted as
answers.

Use the **Phase 8 audit trail and evidence export** dashboard panel to review verification and assistant
audit events. Filter by source, action, resource type, or resource ID to reconstruct a specific analyst
decision chain, such as an observation verification or evidence-package export. Each operator assistant
result also includes an **Export evidence package** action that downloads a JSON package with citations,
source evidence, recent source audit events, and safety boundaries for external academic review or
reproducibility checks. Set `API_ACCESS_TOKEN` in `backend\.env` to require `X-API-Key` on protected
operator, audit, and metrics routes.

Use the **Phase 9 evaluation and readiness metrics** dashboard panel to check whether enough evidence
has been extracted, reviewed, reported, queried, and audited for a credible academic demonstration.

Use the **Phase 10 processing jobs and operations** dashboard panel to inspect recent backend work,
filter jobs by source, and verify whether extraction, detection, reporting, AI drafting, or operator
query workflows completed successfully or need investigation.

## Licensed AMAD Dataset

The AMAD dataset from `InvictusRex/Drone-Based-Reconnaissance-of-Military-Assets` is recorded in
`data/source_catalog.json` for local academic use after license/provenance clearance.

Recommended local location:

```text
data/external/amad/augmented-downsampled
```

After downloading both split ZIP parts, combine and extract them locally under the ignored `data/`
folder. The verified extracted dataset root is:

```text
data/external/amad/augmented-downsampled/extracted/Augmented Downsampled Dataset
```

Inspect YOLO image/label pairing, class distribution, and normalized bounding-box labels with:

```powershell
& .\.venv\Scripts\python.exe tools\inspect_yolo_dataset.py "data\external\amad\augmented-downsampled\extracted\Augmented Downsampled Dataset"
```

Use `--json` when archiving QA output with an experiment run. The JSON report includes the dataset
root, generation timestamp, split image/label pairing, valid label row counts, per-class counts,
and conservative category rollups. AMAD classes are mapped only to `vehicle_like`, `person_like`,
or `unknown_object`; this metadata is for evidence review and human analyst support only, with no
targeting, engagement, weapon, or harm guidance.

Current verified split counts:

| Split | Images | Labels |
| --- | ---: | ---: |
| train | 20,625 | 20,625 |
| val | 3,068 | 3,068 |
| test | 1,745 | 1,745 |

The initial QA pass found matching image/label files across all splits and 10 YOLO label lines with
zero-area boxes. Treat those labels as data-quality issues to filter or fix before detector training
or benchmark reporting.

Create a cleaned derivative dataset under ignored `data/` with:

```powershell
& .\.venv\Scripts\python.exe tools\clean_yolo_dataset.py `
  "data\external\amad\augmented-downsampled\extracted\Augmented Downsampled Dataset" `
  "data\external\amad\augmented-downsampled\cleaned\Augmented Downsampled Dataset" `
  --image-mode hardlink
```

`--image-mode hardlink` avoids duplicating image bytes on the same drive and falls back to copying
if hardlinks are unavailable. Use `--image-mode none` for label-only QA runs.

Validate the cleaned derivative with:

```powershell
& .\.venv\Scripts\python.exe tools\inspect_yolo_dataset.py "data\external\amad\augmented-downsampled\cleaned\Augmented Downsampled Dataset"
```

## Optional YOLO Detector

The API and dashboard support a `yolo` detector, but it is disabled until you configure a local model
file. This avoids implicitly downloading or using unverified weights.

1. Confirm model-weight license/provenance for local academic use.
2. Install optional YOLO runtime dependencies in the project environment if needed:

   ```powershell
   & .\.venv\Scripts\python.exe -m pip install ultralytics
   ```

3. Set `YOLO_MODEL_PATH` in `backend\.env` to a local `.pt` model path under ignored `data/` or
   another approved local folder.
4. Restart the backend and choose **YOLO (optional model)** in the dashboard detector selector.

If `YOLO_MODEL_PATH` is missing, points to a missing file, or `ultralytics` is not installed, the
detector run is marked `error` with a clear message. Baseline detection remains the default path.

Large dataset archives remain under `data/`, which is ignored by Git. Do not commit extracted
images, labels, split archives, model weights, or derived training artifacts.

## Safety Boundary

This prototype is for simulated, synthetic, or public data only. It is designed for evidence-grounded analyst assistance and human review, not operational targeting or autonomous decision-making.

## Compact Verification Matrix

Run these lightweight gates before merging multi-agent MVP workstreams:

```powershell
& .\.venv\Scripts\python.exe scripts\check_dataset_qa.py --root .
& .\.venv\Scripts\python.exe scripts\check_safety_boundary.py --root .
& .\.venv\Scripts\python.exe scripts\check_mvp_evidence_matrix.py --root .
& .\.venv\Scripts\python.exe scripts\check_field_readiness.py --root .
```

The evidence matrix requires Phase 1-10 backend, frontend, and test evidence to pass, including
RTSP 3-5 feed readiness, 24h local retention, movement/tracked-object persistence, and the live
multi-drone dashboard grid. Merge readiness also requires the existing backend tests and frontend
build/lint to pass, with no committed dataset/media payloads or operational targeting guidance.

The field-readiness gate is intentionally lightweight and advisory for deferred deployment items:
database migrations are documented as a production blocker until an Alembic flow is approved, and
browser E2E remains manual/lightweight until a framework dependency is approved.

