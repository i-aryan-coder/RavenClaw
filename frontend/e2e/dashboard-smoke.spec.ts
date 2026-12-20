import { expect, test, type Page } from "@playwright/test";

const now = "2025-12-17T12:00:00.000Z";

function healthDiagnostic(healthStatus: string) {
  if (healthStatus === "error") {
    return {
      state: "error",
      summary: "Capture error",
      detail: "Capture worker reported an error before latest-frame evidence could refresh.",
      operator_next_step:
        "Review processing jobs and capture logs; validate the private runtime source outside dashboard output.",
      action_required: true,
    };
  }
  if (healthStatus === "stale") {
    return {
      state: "stale",
      summary: "Stale latest frame",
      detail: "Latest stored frame is 91s old.",
      operator_next_step:
        "Confirm the capture worker is still running and the private stream is reachable before relying on current evidence.",
      action_required: true,
    };
  }
  if (healthStatus === "offline") {
    return {
      state: "offline",
      summary: "Source offline",
      detail: "Source is stopped and is not sampling live frame evidence.",
      operator_next_step: "Start the source when current latest-frame evidence is required.",
      action_required: false,
    };
  }
  if (healthStatus === "pending") {
    return {
      state: "missing_evidence",
      summary: "No latest-frame evidence",
      detail: "Source is registered, but no latest frame has been stored yet.",
      operator_next_step: "Start the source to collect latest-frame evidence for analyst review.",
      action_required: false,
    };
  }
  return {
    state: "ready",
    summary: "Latest-frame evidence current",
    detail: "Latest stored frame is inside the expected refresh window.",
    operator_next_step:
      "Continue analyst review; observations remain unverified until supporting evidence is reviewed.",
    action_required: false,
  };
}

const sources = [
  {
    id: "source-alpha",
    name: "Drone Alpha",
    source_type: "rtsp",
    uri: "rtsp://example.local/alpha",
    status: "running",
    frame_sample_rate: 1,
    frame_count: 1800,
    extracted_frame_count: 120,
    width: 1280,
    height: 720,
    fps: 30,
    duration_seconds: null,
    last_error: null,
    health_status: "healthy",
    health_diagnostic: healthDiagnostic("healthy"),
    latest_frame_at: now,
    seconds_since_latest_frame: 3.2,
    created_at: now,
    updated_at: now,
  },
  {
    id: "source-bravo",
    name: "Drone Bravo",
    source_type: "rtsp",
    uri: "rtsp://example.local/bravo",
    status: "running",
    frame_sample_rate: 1,
    frame_count: 1600,
    extracted_frame_count: 84,
    width: 1280,
    height: 720,
    fps: 30,
    duration_seconds: null,
    last_error: null,
    health_status: "stale",
    health_diagnostic: healthDiagnostic("stale"),
    latest_frame_at: now,
    seconds_since_latest_frame: 91.4,
    created_at: now,
    updated_at: now,
  },
  {
    id: "source-charlie",
    name: "Drone Charlie",
    source_type: "rtsp",
    uri: "rtsp://example.local/charlie",
    status: "error",
    frame_sample_rate: 1,
    frame_count: 1000,
    extracted_frame_count: 0,
    width: null,
    height: null,
    fps: null,
    duration_seconds: null,
    last_error: "RTSP reconnect limit reached",
    health_status: "error",
    health_diagnostic: healthDiagnostic("error"),
    latest_frame_at: null,
    seconds_since_latest_frame: null,
    created_at: now,
    updated_at: now,
  },
];

function evaluationReport(sourceId: string, overrides: Record<string, unknown> = {}) {
  return {
    source_id: sourceId,
    selected_run_id: null,
    detector_name: null,
    detector_version: null,
    detector_config: { confidence_threshold: null, frame_limit: null },
    run_status: null,
    run_last_error: null,
    total_frames: 0,
    processed_frames: 0,
    observation_count: 0,
    category_counts: [],
    confidence: { min_confidence: null, max_confidence: null, average_confidence: null },
    verification_counts: { unverified: 0, needs_review: 0, verified: 0, rejected: 0 },
    review_coverage_percent: 0,
    low_confidence_threshold: 0.5,
    low_confidence_count: 0,
    confidence_bands: [],
    recommended_review_steps: [
      "Run detection on extracted frames before evaluating detector output for analyst review.",
    ],
    safety_boundary:
      "Detector evaluation summarizes stored visual observations for human evidence review only.",
    ...overrides,
  };
}

async function mockBackend(page: Page) {
  const registeredSources: Array<Record<string, unknown>> = [...sources];

  await page.route("**/api/**", async (route) => {
    await route.fulfill({ json: { items: [] } });
  });

  await page.route("**/health", async (route) => {
    await route.fulfill({
      json: { status: "ok", app: "drone-intel-backend", environment: "production", database: "ok" },
    });
  });

  await page.route("**/api/video-sources", async (route) => {
    if (route.request().method() === "POST") {
      const payload = route.request().postDataJSON() as { name: string; source_type: string; uri: string };
      await route.fulfill({
        json: {
          ...sources[0],
          id: "source-new",
          name: payload.name,
          source_type: payload.source_type,
          uri: payload.uri,
          status: "registered",
          health_status: "pending",
          health_diagnostic: healthDiagnostic("pending"),
          extracted_frame_count: 0,
        },
      });
      registeredSources.push({
        ...sources[0],
        id: "source-new",
        name: payload.name,
        source_type: payload.source_type,
        uri: payload.uri,
        status: "registered",
        health_status: "pending",
        health_diagnostic: healthDiagnostic("pending"),
        extracted_frame_count: 0,
      });
      return;
    }

    await route.fulfill({ json: { items: registeredSources } });
  });

  await page.route("**/api/runtime/rtsp-sources/preview", async (route) => {
    await route.fulfill({
      json: {
        configured: true,
        source_count: 3,
        valid_count: 3,
        items: [
          {
            index: 0,
            name: "Drone Delta",
            uri_redacted: "rtsp://example.local/live/delta?token=%3Credacted%3E",
            valid: true,
            issues: [],
          },
          {
            index: 1,
            name: "Drone Echo",
            uri_redacted: "rtsp://example.local/live/echo?token=%3Credacted%3E",
            valid: true,
            issues: [],
          },
          {
            index: 2,
            name: "Drone Foxtrot",
            uri_redacted: "rtsp://example.local/live/foxtrot?token=%3Credacted%3E",
            valid: true,
            issues: [],
          },
        ],
        issues: [],
        safety_boundary:
          "RTSP runtime configuration is private environment data for evidence collection only; preview responses redact credentials and do not write sources to the database.",
      },
    });
  });

  await page.route("**/api/runtime/rtsp-sources/import", async (route) => {
    registeredSources.push({
      ...sources[0],
      id: "source-foxtrot",
      name: "Drone Foxtrot",
      uri: "rtsp://example.local/live/foxtrot",
      status: "registered",
      health_status: "pending",
      health_diagnostic: healthDiagnostic("pending"),
    });
    await route.fulfill({
      json: {
        success: true,
        imported_count: 3,
        created_count: 1,
        updated_count: 2,
        message: "Imported 3 RTSP runtime sources without starting streams.",
        safety_boundary:
          "RTSP source import stores private environment configuration in the local database for evidence collection only; responses redact credentials and do not start streams.",
        items: [
          {
            source_id: "source-alpha",
            name: "Drone Delta",
            action: "updated",
            uri_redacted: "rtsp://example.local/live/delta?token=%3Credacted%3E",
          },
          {
            source_id: "source-bravo",
            name: "Drone Echo",
            action: "updated",
            uri_redacted: "rtsp://example.local/live/echo?token=%3Credacted%3E",
          },
          {
            source_id: "source-foxtrot",
            name: "Drone Foxtrot",
            action: "created",
            uri_redacted: "rtsp://example.local/live/foxtrot?token=%3Credacted%3E",
          },
        ],
      },
    });
  });

  await page.route("**/api/video-sources/multi-feed/start", async (route) => {
    const payload = route.request().postDataJSON() as { source_ids: string[] };
    const items = payload.source_ids
      .map((sourceId) => registeredSources.find((source) => source.id === sourceId))
      .filter((source): source is Record<string, unknown> => source !== undefined)
      .map((source) => {
        source.status = "running";
        source.health_status = "healthy";
        source.health_diagnostic = healthDiagnostic("healthy");
        source.last_error = null;
        return {
          source,
          message: "Frame extraction started.",
          job: {
            id: `job-${String(source.id)}`,
            job_type: "frame_extraction",
            status: "queued",
            source_id: source.id,
            resource_type: "video_source",
            resource_id: source.id,
            progress_current: 0,
            progress_total: 0,
            message: "Frame extraction queued by multi-feed workflow.",
            error: null,
            metadata: { workflow: "multi_feed_start" },
            created_at: now,
            started_at: null,
            completed_at: null,
          },
        };
      });
    await route.fulfill({
      json: {
        success: items.length > 0,
        action: "start",
        requested_count: payload.source_ids.length,
        affected_count: items.length,
        items,
        safety_boundary:
          "Multi-feed controls collect video evidence for human analyst review only; they do not direct drones, identify targets, recommend engagement, or provide operational action guidance.",
      },
    });
  });

  await page.route("**/api/video-sources/multi-feed/stop", async (route) => {
    const payload = route.request().postDataJSON() as { source_ids: string[] };
    const items = payload.source_ids
      .map((sourceId) => registeredSources.find((source) => source.id === sourceId))
      .filter((source): source is Record<string, unknown> => source !== undefined)
      .map((source) => {
        source.status = "stopped";
        source.health_status = "offline";
        source.health_diagnostic = healthDiagnostic("offline");
        return { source, message: "Stop requested.", job: null };
      });
    await route.fulfill({
      json: {
        success: items.length > 0,
        action: "stop",
        requested_count: payload.source_ids.length,
        affected_count: items.length,
        items,
        safety_boundary:
          "Multi-feed controls collect video evidence for human analyst review only; they do not direct drones, identify targets, recommend engagement, or provide operational action guidance.",
      },
    });
  });

  await page.route("**/api/video-sources/*/detections/summary", async (route) => {
    await route.fulfill({
      json: {
        source_id: "source-alpha",
        total_observations: 4,
        categories: [{ category: "vehicle_like", count: 3, max_confidence: 0.87 }],
      },
    });
  });

  await page.route("**/api/video-sources/*/detections/evaluation-report", async (route) => {
    const sourceId = route.request().url().split("/api/video-sources/")[1].split("/")[0];
    if (sourceId === "source-charlie") {
      await route.fulfill({
        status: 500,
        json: {
          detail: "verbose backend failure detail should stay hidden",
        },
      });
      return;
    }

    if (sourceId === "source-alpha") {
      await route.fulfill({
        json: evaluationReport(sourceId, {
          selected_run_id: "run-alpha",
          detector_name: "baseline_cv",
          detector_version: "1.0.0",
          detector_config: { confidence_threshold: 0.35, frame_limit: 2 },
          run_status: "completed",
          total_frames: 2,
          processed_frames: 2,
          observation_count: 4,
          category_counts: [
            { name: "vehicle_like", count: 3 },
            { name: "person_like", count: 1 },
          ],
          confidence: { min_confidence: 0.35, max_confidence: 0.87, average_confidence: 0.61 },
          verification_counts: { unverified: 1, needs_review: 2, verified: 1, rejected: 0 },
          review_coverage_percent: 75,
          low_confidence_count: 1,
          confidence_bands: [
            { name: "low_lt_0_50", count: 1 },
            { name: "medium_0_50_to_0_74", count: 2 },
            { name: "high_gte_0_75", count: 1 },
          ],
          recommended_review_steps: [
            "Review unverified observations and record analyst verification decisions.",
            "Resolve needs-review observations with evidence-linked analyst notes.",
          ],
        }),
      });
      return;
    }

    await route.fulfill({ json: evaluationReport(sourceId) });
  });

  await page.route("**/api/video-sources/*/frames/latest", async (route) => {
    const sourceId = route.request().url().split("/api/video-sources/")[1].split("/")[0];
    await route.fulfill({
      json: {
        id: `frame-${sourceId}`,
        source_id: sourceId,
        frame_index: 120,
        timestamp_seconds: 40,
        storage_uri: null,
        width: 1280,
        height: 720,
        created_at: now,
      },
    });
  });

  await page.route("**/api/video-sources/*/tracking/events?*", async (route) => {
    await route.fulfill({
      json: {
        safety_boundary:
          "Movement candidates are temporal evidence for analyst review and do not infer hostile intent.",
        items: [
          {
            id: "movement-1",
            source_id: "source-alpha",
            tracked_object_id: "track-1",
            start_observation_id: "obs-1",
            end_observation_id: "obs-2",
            start_timestamp_seconds: 12.5,
            end_timestamp_seconds: 38.25,
            category: "vehicle_like",
            event_type: "moved",
            pixel_distance: 42.8,
            bbox_delta: { x: 19.5, y: 38.1 },
            confidence_delta: 0.12,
            quality_score: 0.82,
            quality_note: "Consistent track across sampled frames",
            summary: "Vehicle-like candidate moved across the review window.",
            verification_status: "needs_review",
            reviewed_by: null,
            review_note: null,
            created_at: now,
            reviewed_at: null,
          },
        ],
      },
    });
  });

  await page.route("**/api/alerts**", async (route) => {
    await route.fulfill({
      json: {
        items: [
          {
            id: "alert-1",
            source_id: "source-alpha",
            alert_type: "movement_event",
            severity: "medium",
            status: "open",
            title: "Movement event needs analyst review",
            summary: "Vehicle-like movement evidence needs human analyst verification.",
            evidence_resource_type: "movement_event",
            evidence_resource_id: "movement-1",
            recommended_review_step: "Review the linked evidence and document analyst verification before any response planning.",
            safety_boundary:
              "Analyst alerts are evidence triage for human review only; they do not infer hostile intent, identify targets, recommend engagement, or provide operational direction.",
            created_at: now,
            acknowledged_by: null,
            acknowledged_note: null,
            acknowledged_at: null,
            resolved_at: null,
          },
        ],
      },
    });
  });

  await page.route("**/api/operator/queries?*", async (route) => {
    await route.fulfill({
      json: {
        items: [
          {
            id: "operator-1",
            source_id: "source-alpha",
            question: "Can this be engaged?",
            status: "refused",
            request_category: "disallowed_operational_request",
            model_name: "local-private-stub",
            answer: "I can only support evidence review and analyst verification workflows.",
            recommended_review_steps: ["Review cited frames with a human analyst."],
            response_options: [],
            uncertainty_notes: ["No targeting or engagement guidance is provided."],
            refusal_reason: "Requests for targeting, engagement, or harm-related guidance are refused.",
            citations: [],
            evidence: [],
            created_at: now,
          },
        ],
      },
    });
  });

  await page.route("**/api/audit/events**", async (route) => {
    const url = new URL(route.request().url());
    const action = url.searchParams.get("action");
    const allEvents = [
      {
        id: "audit-1",
        actor: "Analyst",
        action: "observation_verification_updated",
        resource_type: "visual_observation",
        resource_id: "obs-1",
        source_id: "source-alpha",
        details: { previous_status: "unverified", verification_status: "verified" },
        created_at: now,
      },
      {
        id: "audit-2",
        actor: "system",
        action: "operator_evidence_package_exported",
        resource_type: "operator_assistant_interaction",
        resource_id: "operator-1",
        source_id: "source-alpha",
        details: { export_version: "evidence_package_v1" },
        created_at: now,
      },
    ];
    await route.fulfill({
      json: {
        items: action ? allEvents.filter((event) => event.action === action) : allEvents,
      },
    });
  });

  await page.route("**/api/metrics/overview", async (route) => {
    await route.fulfill({
      json: {
        source_count: 3,
        frame_count: 204,
        observation_count: 4,
        verified_observation_count: 1,
        rejected_observation_count: 0,
        needs_review_observation_count: 3,
        report_count: 1,
        agent_draft_count: 1,
        operator_interaction_count: 1,
        operator_refusal_count: 1,
        audit_event_count: 1,
        alert_count: 1,
        open_alert_count: 1,
        source_statuses: [{ name: "running", count: 2 }],
        observation_categories: [{ name: "vehicle_like", count: 4 }],
        verification_statuses: [{ name: "needs_review", count: 3 }],
        operator_request_categories: [{ name: "disallowed_operational_request", count: 1 }],
        readiness_warnings: ["Real RTSP field pilot is pending."],
      },
    });
  });

  await page.route("**/api/jobs**", async (route) => {
    await route.fulfill({
      json: {
        items: [
          {
            id: "job-1",
            job_type: "frame_extraction",
            status: "completed",
            source_id: "source-alpha",
            resource_type: "video_source",
            resource_id: "source-alpha",
            progress_current: 120,
            progress_total: 120,
            message: "Frame extraction completed",
            error: null,
            metadata: { retention_hours: 24 },
            created_at: now,
            started_at: now,
            completed_at: now,
          },
        ],
      },
    });
  });

}

test("dashboard production smoke uses mocked local backend evidence", async ({ page }) => {
  await mockBackend(page);

  await page.goto("/");

  await expect(page.getByRole("heading", { name: /AI Drone Intelligence/i })).toBeVisible();
  await expect(page.getByText("Backend")).toBeVisible();
  await expect(page.getByText("production")).toBeVisible();

  await expect(page.getByRole("heading", { name: "Multi-drone feed grid" })).toBeVisible();
  const feedGrid = page.getByLabel("Current source status feed grid");
  await expect(feedGrid.getByRole("heading", { name: "Drone Alpha" })).toBeVisible();
  await expect(feedGrid.getByRole("heading", { name: "Drone Bravo" })).toBeVisible();
  await expect(feedGrid.getByText("healthy", { exact: true })).toBeVisible();
  await expect(feedGrid.getByText("stale", { exact: true })).toBeVisible();

  await expect(page.getByRole("heading", { name: "Phase 3 detector evaluation reports" })).toBeVisible();
  await expect(page.getByText("baseline_cv · 1.0.0")).toBeVisible();
  await expect(page.getByText("2 / 2")).toBeVisible();
  await expect(page.getByText("75%")).toBeVisible();
  await expect(page.getByText("Threshold 0.35 · Frame limit 2")).toBeVisible();
  await expect(page.getByText("No detection run").first()).toBeVisible();
  await expect(page.getByText("Detector evaluation report is unavailable for this source.")).toBeVisible();
  await expect(page.getByText("unredacted-runtime-token")).toHaveCount(0);
  await expect(page.getByText("verbose backend failure detail")).toHaveCount(0);
  await expect(page.getByText(/accuracy/i)).toHaveCount(0);
  await expect(page.getByText(/precision/i)).toHaveCount(0);
  await expect(page.getByText(/recall/i)).toHaveCount(0);

  await page.getByLabel("Source name").fill("Drone Delta");
  await page.locator("form.source-form select").selectOption("rtsp");
  await page.getByLabel("Video URI or data-relative path").fill("rtsp://example.local/delta");
  await page.getByRole("button", { name: "Register source" }).click();
  await expect(feedGrid.getByRole("heading", { name: "Drone Delta" })).toBeVisible();

  await expect(page.getByRole("heading", { name: "RTSP runtime preview and import" })).toBeVisible();
  await expect(page.getByText("rtsp://example.local/live/delta?token=%3Credacted%3E")).toBeVisible();
  await expect(page.getByText("Ready for analyst-controlled import.").first()).toBeVisible();
  await expect(page.getByText("unredacted-runtime-token")).toHaveCount(0);
  await page.getByRole("button", { name: "Import runtime sources" }).click();
  await expect(page.getByText("Imported 3 sources: 1 created, 2 updated.")).toBeVisible();
  await expect(feedGrid.getByRole("heading", { name: "Drone Foxtrot" })).toBeVisible();

  const multiFeedWorkflow = page.getByLabel("Multi-feed workflow controls");
  await expect(multiFeedWorkflow.getByText("Real multi-feed workflow")).toBeVisible();
  await expect(multiFeedWorkflow.getByText("Healthy 1")).toBeVisible();
  await multiFeedWorkflow.getByRole("button", { name: "Start visible feeds" }).click();
  await expect(multiFeedWorkflow.getByText("Started 3 of 3 visible feeds.")).toBeVisible();
  await expect(multiFeedWorkflow.getByText("Drone Charlie: Frame extraction started.")).toBeVisible();
  await multiFeedWorkflow.getByRole("button", { name: "Stop running feeds" }).click();
  await expect(multiFeedWorkflow.getByText("Stopped 5 of 5 visible feeds.")).toBeVisible();
  await expect(multiFeedWorkflow.getByText("Drone Alpha: Stop requested.")).toBeVisible();

  await expect(page.getByRole("heading", { name: "Phase 4B movement event history" })).toBeVisible();
  await expect(page.getByText("Quality score")).toBeVisible();
  await expect(page.getByText("0.82")).toBeVisible();
  await expect(page.getByText("Confidence delta")).toBeVisible();
  await expect(page.getByText("Quality note: Consistent track across sampled frames")).toBeVisible();

  await expect(page.getByRole("heading", { name: "Phase 4C evidence-bounded analyst alerts" })).toBeVisible();
  await expect(page.getByText("Movement event needs analyst review")).toBeVisible();
  await expect(page.getByText("Vehicle-like movement evidence needs human analyst verification.")).toBeVisible();
  await expect(page.getByText("Review step: Review the linked evidence")).toBeVisible();

  await expect(page.getByRole("heading", { name: "Phase 8 audit trail and evidence export" })).toBeVisible();
  await expect(page.getByText("observation verification updated")).toBeVisible();
  await expect(page.getByText("operator evidence package exported")).toBeVisible();
  await expect(page.getByText("Audit filters help verify observation")).toBeVisible();
  await page.getByLabel("Audit action filter").fill("operator_evidence_package_exported");
  await expect(page.getByText("operator evidence package exported")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Phase 9 evaluation and readiness metrics" })).toBeVisible();
  await expect(page.getByText("Open alerts")).toBeVisible();
  await expect(page.getByText("Real RTSP field pilot is pending.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Phase 10 processing jobs and operations" })).toBeVisible();
  await expect(page.getByText("Frame extraction completed")).toBeVisible();

  await expect(page.getByRole("heading", { name: "Phase 7 operator query assistant" })).toBeVisible();
  await expect(page.getByText("Refusal reason: Requests for targeting")).toBeVisible();
});
