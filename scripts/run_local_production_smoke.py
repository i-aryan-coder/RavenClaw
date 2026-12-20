"""Run the local production smoke sequence for the Maven MVP.

The default mode runs the Docker-backed production stack, probes health and protected
endpoints, and then runs the deterministic dashboard smoke. Use --preflight-only to
verify that the repository and host are ready without starting containers or requiring
private runtime secrets.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

DEFAULT_BASE_URL = "http://localhost:8080"
MIN_API_TOKEN_LENGTH = 32
REQUIRED_FILES = (
    Path("docker-compose.prod.yml"),
    Path("backend") / ".env.production.example",
    Path("backend") / "alembic.ini",
    Path("frontend") / "package.json",
    Path("frontend") / "e2e" / "dashboard-smoke.spec.ts",
)
SENSITIVE_ENV_NAMES = ("API_ACCESS_TOKEN", "POSTGRES_PASSWORD", "RTSP_SOURCES_JSON")
MIN_RTSP_SOURCES = 3
MAX_RTSP_SOURCES = 5


@dataclass(frozen=True)
class RuntimeSecrets:
    api_token: str | None
    postgres_password: str | None


@dataclass(frozen=True)
class RtspPreflightItem:
    index: int
    name: str
    valid: bool
    issues: tuple[str, ...]


@dataclass(frozen=True)
class RtspHealthChecklistItem:
    index: int
    source_id: str
    name: str
    status: str
    health_status: str
    diagnostic_state: str
    diagnostic_summary: str
    operator_next_step: str
    action_required: bool
    latest_frame_present: bool


def redact(value: str | None) -> str:
    if not value:
        return "<unset>"
    return f"<set:{len(value)} chars>"


def repo_root_from_script() -> Path:
    return Path(__file__).resolve().parents[1]


def load_runtime_secrets(env: dict[str, str]) -> RuntimeSecrets:
    return RuntimeSecrets(
        api_token=env.get("API_ACCESS_TOKEN"),
        postgres_password=env.get("POSTGRES_PASSWORD"),
    )


def validate_runtime_secrets(secrets: RuntimeSecrets) -> list[str]:
    issues: list[str] = []
    if not secrets.postgres_password:
        issues.append("POSTGRES_PASSWORD must be set outside source control.")
    if not secrets.api_token:
        issues.append("API_ACCESS_TOKEN must be set outside source control.")
    elif len(secrets.api_token) < MIN_API_TOKEN_LENGTH:
        issues.append(f"API_ACCESS_TOKEN must be at least {MIN_API_TOKEN_LENGTH} characters.")
    return issues


def validate_rtsp_sources_json(raw_sources_json: str | None) -> tuple[list[RtspPreflightItem], list[str]]:
    if not raw_sources_json or not raw_sources_json.strip():
        return [], ["RTSP_SOURCES_JSON is not configured; real RTSP field validation will be skipped."]

    try:
        parsed = json.loads(raw_sources_json)
    except json.JSONDecodeError as exc:
        return [], [f"RTSP_SOURCES_JSON is invalid JSON: {exc.msg}."]

    if not isinstance(parsed, list):
        return [], ["RTSP_SOURCES_JSON must be a JSON array of source objects."]

    issues: list[str] = []
    if len(parsed) < MIN_RTSP_SOURCES:
        issues.append(f"Configure at least {MIN_RTSP_SOURCES} RTSP sources for MVP field validation.")
    if len(parsed) > MAX_RTSP_SOURCES:
        issues.append(f"Configure no more than {MAX_RTSP_SOURCES} RTSP sources for this MVP profile.")

    seen_names: set[str] = set()
    items: list[RtspPreflightItem] = []
    for index, value in enumerate(parsed, start=1):
        source_issues: list[str] = []
        if not isinstance(value, dict):
            items.append(
                RtspPreflightItem(
                    index=index,
                    name="",
                    valid=False,
                    issues=("Source entry must be an object with name and uri fields.",),
                )
            )
            continue

        name = _string_field(value, "name")
        uri = _string_field(value, "uri")
        if not name:
            source_issues.append("Source name is required.")
        elif name in seen_names:
            source_issues.append("Source name must be unique; duplicate names would update by name later.")
        else:
            seen_names.add(name)

        if not uri:
            source_issues.append("RTSP URI is required.")
        else:
            parsed_uri = urlsplit(uri)
            if parsed_uri.scheme not in {"rtsp", "rtsps"}:
                source_issues.append("RTSP URI must use rtsp:// or rtsps://.")
            if not parsed_uri.netloc:
                source_issues.append("RTSP URI must include a host.")

        items.append(
            RtspPreflightItem(
                index=index,
                name=name,
                valid=not source_issues,
                issues=tuple(source_issues),
            )
        )

    return items, issues


def _string_field(value: dict[str, Any], field_name: str) -> str:
    raw_field = value.get(field_name)
    return raw_field.strip() if isinstance(raw_field, str) else ""


def collect_preflight_issues(root: Path, require_runtime_secrets: bool, env: dict[str, str]) -> list[str]:
    issues: list[str] = []
    for relative_path in REQUIRED_FILES:
        if not (root / relative_path).exists():
            issues.append(f"missing required file: {relative_path}")

    if shutil.which("docker") is None:
        issues.append("docker CLI is not available on PATH.")

    frontend_package = root / "frontend" / "package.json"
    if frontend_package.exists():
        package = json.loads(frontend_package.read_text(encoding="utf-8"))
        if "test:e2e" not in package.get("scripts", {}):
            issues.append("frontend package.json is missing the test:e2e script.")

    if require_runtime_secrets:
        issues.extend(validate_runtime_secrets(load_runtime_secrets(env)))
    rtsp_items, rtsp_issues = validate_rtsp_sources_json(env.get("RTSP_SOURCES_JSON"))
    if env.get("RTSP_SOURCES_JSON"):
        issues.extend(rtsp_issues)
        for item in rtsp_items:
            issues.extend(f"RTSP source {item.index}: {issue}" for issue in item.issues)
    return issues


def safe_env_snapshot(env: dict[str, str]) -> dict[str, str]:
    return {name: redact(env.get(name)) for name in SENSITIVE_ENV_NAMES}


def print_rtsp_preflight_report(env: dict[str, str]) -> None:
    items, issues = validate_rtsp_sources_json(env.get("RTSP_SOURCES_JSON"))
    if not env.get("RTSP_SOURCES_JSON"):
        print("NEXT: RTSP_SOURCES_JSON is unset; real RTSP field validation will be skipped.")
        return

    valid_count = sum(1 for item in items if item.valid)
    print(
        "RTSP source preflight: "
        f"configured_count={len(items)!r} valid_count={valid_count!r} expected_range='{MIN_RTSP_SOURCES}-{MAX_RTSP_SOURCES}'"
    )
    for issue in issues:
        print(f"FAIL: {issue}")
    for item in items:
        label = item.name or f"Source {item.index}"
        if item.valid:
            print(f"PASS: RTSP source {item.index} ({label}) has required private runtime fields")
        else:
            for issue in item.issues:
                print(f"FAIL: RTSP source {item.index} ({label}): {issue}")


def run_command(command: list[str], *, cwd: Path, env: dict[str, str]) -> None:
    print(f"RUN: {' '.join(command)}")
    completed = subprocess.run(command, cwd=cwd, env=env, check=False)
    if completed.returncode != 0:
        raise RuntimeError(f"command failed with exit code {completed.returncode}: {' '.join(command)}")


def request_json(
    method: str,
    url: str,
    *,
    api_token: str | None = None,
    payload: dict[str, Any] | None = None,
    timeout_seconds: float = 10,
) -> dict[str, Any]:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Accept": "application/json"}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    if api_token:
        headers["X-API-Key"] = api_token
    request = Request(url, data=body, headers=headers, method=method)
    with urlopen(request, timeout=timeout_seconds) as response:
        return json.loads(response.read().decode("utf-8"))


def wait_for_endpoint(
    url: str,
    *,
    timeout_seconds: float,
    poll_interval_seconds: float,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_seconds
    last_error: str | None = None
    while time.monotonic() < deadline:
        try:
            return request_json("GET", url, timeout_seconds=poll_interval_seconds)
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_error = str(exc)
            time.sleep(poll_interval_seconds)
    raise RuntimeError(f"endpoint did not become ready: {url}; last error: {last_error}")


def run_production_stack(root: Path, env: dict[str, str]) -> None:
    compose = ["docker", "compose", "-f", "docker-compose.prod.yml"]
    run_command(compose + ["--profile", "migration", "run", "--rm", "backend-migrate"], cwd=root, env=env)
    run_command(compose + ["--profile", "retention", "up", "--build", "-d"], cwd=root, env=env)


def run_http_smoke(
    base_url: str,
    *,
    api_token: str,
    timeout_seconds: float,
    poll_interval_seconds: float,
) -> None:
    normalized = base_url.rstrip("/")
    live = wait_for_endpoint(
        f"{normalized}/health/live",
        timeout_seconds=timeout_seconds,
        poll_interval_seconds=poll_interval_seconds,
    )
    print(f"PASS: liveness returned {live.get('status')!r}")

    ready = wait_for_endpoint(
        f"{normalized}/health/ready",
        timeout_seconds=timeout_seconds,
        poll_interval_seconds=poll_interval_seconds,
    )
    print(f"PASS: readiness returned database={ready.get('database')!r}")

    metrics = request_json("GET", f"{normalized}/api/metrics/overview", api_token=api_token)
    print(f"PASS: metrics returned source_count={metrics.get('source_count')!r}")

    cleanup = request_json(
        "POST",
        f"{normalized}/api/maintenance/retention/cleanup",
        api_token=api_token,
        payload={"retention_hours": 24},
    )
    print(f"PASS: retention cleanup returned total_removed_frames={cleanup.get('total_removed_frames')!r}")


def run_rtsp_runtime_smoke(base_url: str, *, api_token: str, env: dict[str, str]) -> None:
    if not env.get("RTSP_SOURCES_JSON"):
        print("SKIP: RTSP runtime smoke skipped because RTSP_SOURCES_JSON is unset")
        return

    normalized = base_url.rstrip("/")
    preview = request_json(
        "GET",
        f"{normalized}/api/runtime/rtsp-sources/preview",
        api_token=api_token,
    )
    valid_count = int(preview.get("valid_count") or 0)
    print(
        "PASS: RTSP runtime preview returned "
        f"source_count={preview.get('source_count')!r} valid_count={valid_count!r}"
    )
    if valid_count == 0:
        print("SKIP: RTSP import/start smoke skipped because no valid runtime sources were previewed")
        return

    imported = request_json(
        "POST",
        f"{normalized}/api/runtime/rtsp-sources/import",
        api_token=api_token,
    )
    imported_items = imported.get("items") or []
    source_ids = [item["source_id"] for item in imported_items[:5] if item.get("source_id")]
    print(f"PASS: RTSP runtime import returned imported_count={imported.get('imported_count')!r}")
    if not source_ids:
        print("SKIP: multi-feed start smoke skipped because import returned no source IDs")
        return

    started_source_ids: list[str] = []
    try:
        started = request_json(
            "POST",
            f"{normalized}/api/video-sources/multi-feed/start",
            api_token=api_token,
            payload={"source_ids": source_ids},
        )
        started_source_ids = source_ids
        print(
            "PASS: multi-feed start returned "
            f"requested_count={started.get('requested_count')!r} affected_count={started.get('affected_count')!r}"
        )

        health = request_json(
            "GET",
            f"{normalized}/api/video-sources/multi-feed/health",
            api_token=api_token,
        )
        print(
            "PASS: multi-feed health returned "
            f"running_count={health.get('running_count')!r} healthy_count={health.get('healthy_count')!r} "
            f"stale_count={health.get('stale_count')!r} error_count={health.get('error_count')!r}"
        )
        print_rtsp_health_checklist(health)
        print_rtsp_health_guidance(health)

        for source_id in source_ids:
            try:
                frame = request_json(
                    "GET",
                    f"{normalized}/api/video-sources/{source_id}/frames/latest",
                    api_token=api_token,
                    timeout_seconds=5,
                )
            except HTTPError as exc:
                if exc.code == 404:
                    print(
                        "NEXT: latest frame not available yet; check source health, "
                        f"processing jobs, and capture logs for source_id={source_id}"
                    )
                    continue
                raise
            print(
                "PASS: latest frame endpoint returned "
                f"source_id={source_id} frame_index={frame.get('frame_index')!r}"
            )
    finally:
        if started_source_ids:
            stopped = request_json(
                "POST",
                f"{normalized}/api/video-sources/multi-feed/stop",
                api_token=api_token,
                payload={"source_ids": started_source_ids},
            )
            print(
                "PASS: multi-feed stop returned "
                f"requested_count={stopped.get('requested_count')!r} affected_count={stopped.get('affected_count')!r}"
            )


def print_rtsp_health_guidance(health: dict[str, Any]) -> None:
    pending_count = int(health.get("pending_count") or 0)
    stale_count = int(health.get("stale_count") or 0)
    error_count = int(health.get("error_count") or 0)
    if pending_count:
        print("NEXT: pending feeds are warming up; recheck latest-frame evidence and processing jobs.")
    if stale_count:
        print("NEXT: stale feeds need latest-frame troubleshooting before field-readiness sign-off.")
    if error_count:
        print("NEXT: errored feeds need last_error and capture-log review before analyst validation.")


def print_rtsp_health_checklist(health: dict[str, Any]) -> None:
    items = _rtsp_health_checklist_items(health)
    if not items:
        print("NEXT: RTSP health checklist has no per-source entries to review.")
        return

    action_required_count = sum(1 for item in items if item.action_required)
    latest_frame_count = sum(1 for item in items if item.latest_frame_present)
    print(
        "RTSP health checklist: "
        f"source_count={len(items)!r} latest_frame_count={latest_frame_count!r} "
        f"action_required_count={action_required_count!r}"
    )
    for item in items:
        result = _health_checklist_result(item)
        label = item.name or item.source_id or f"Source {item.index}"
        print(
            f"{result}: RTSP source {item.index} ({label}) "
            f"status={item.status!r} health={item.health_status!r} "
            f"diagnostic={item.diagnostic_state!r} latest_frame_present={item.latest_frame_present!r}"
        )
        if item.diagnostic_summary:
            print(f"INFO: RTSP source {item.index} diagnostic summary: {item.diagnostic_summary}")
        if item.action_required and item.operator_next_step:
            print(f"NEXT: RTSP source {item.index}: {item.operator_next_step}")


def _rtsp_health_checklist_items(health: dict[str, Any]) -> list[RtspHealthChecklistItem]:
    raw_items = health.get("items") or []
    if not isinstance(raw_items, list):
        return []

    items: list[RtspHealthChecklistItem] = []
    for index, raw_item in enumerate(raw_items, start=1):
        if not isinstance(raw_item, dict):
            continue
        diagnostic = raw_item.get("health_diagnostic") or {}
        if not isinstance(diagnostic, dict):
            diagnostic = {}
        items.append(
            RtspHealthChecklistItem(
                index=index,
                source_id=_safe_string(raw_item.get("id")),
                name=_safe_string(raw_item.get("name")),
                status=_safe_string(raw_item.get("status")),
                health_status=_safe_string(raw_item.get("health_status")),
                diagnostic_state=_safe_string(diagnostic.get("state")),
                diagnostic_summary=_safe_string(diagnostic.get("summary")),
                operator_next_step=_safe_string(diagnostic.get("operator_next_step")),
                action_required=bool(diagnostic.get("action_required")),
                latest_frame_present=raw_item.get("latest_frame_at") is not None,
            )
        )
    return items


def _safe_string(value: object) -> str:
    return value if isinstance(value, str) else ""


def _health_checklist_result(item: RtspHealthChecklistItem) -> str:
    if item.health_status == "healthy" and item.latest_frame_present and not item.action_required:
        return "PASS"
    if item.health_status in {"error", "stale"} or item.action_required:
        return "FAIL"
    return "WAIT"


def run_browser_smoke(root: Path, env: dict[str, str]) -> None:
    run_command(["npm", "run", "test:e2e", "--", "dashboard-smoke.spec.ts"], cwd=root / "frontend", env=env)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=repo_root_from_script(), help="repository root")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help="production frontend/base URL")
    parser.add_argument("--preflight-only", action="store_true", help="check local prerequisites only")
    parser.add_argument("--skip-compose", action="store_true", help="do not run docker compose steps")
    parser.add_argument("--skip-browser-smoke", action="store_true", help="do not run Playwright smoke")
    parser.add_argument("--timeout-seconds", type=float, default=120, help="HTTP readiness timeout")
    parser.add_argument("--poll-interval-seconds", type=float, default=3, help="HTTP poll interval")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    root = args.root.resolve()
    env = os.environ.copy()
    require_runtime_secrets = not args.preflight_only
    issues = collect_preflight_issues(root, require_runtime_secrets, env)
    print(f"Runtime secret status: {safe_env_snapshot(env)}")
    print_rtsp_preflight_report(env)

    if issues:
        for issue in issues:
            print(f"FAIL: {issue}")
        return 1

    if args.preflight_only:
        missing = validate_runtime_secrets(load_runtime_secrets(env))
        for issue in missing:
            print(f"NEXT: {issue}")
        print("PASS: production smoke preflight completed without starting services")
        return 0

    secrets = load_runtime_secrets(env)
    assert secrets.api_token is not None
    if not args.skip_compose:
        run_production_stack(root, env)
    run_http_smoke(
        args.base_url,
        api_token=secrets.api_token,
        timeout_seconds=args.timeout_seconds,
        poll_interval_seconds=args.poll_interval_seconds,
    )
    run_rtsp_runtime_smoke(args.base_url, api_token=secrets.api_token, env=env)
    if not args.skip_browser_smoke:
        run_browser_smoke(root, env)
    print("PASS: local production smoke completed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
