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


@dataclass(frozen=True)
class RuntimeSecrets:
    api_token: str | None
    postgres_password: str | None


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
    return issues


def safe_env_snapshot(env: dict[str, str]) -> dict[str, str]:
    return {name: redact(env.get(name)) for name in SENSITIVE_ENV_NAMES}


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

    started = request_json(
        "POST",
        f"{normalized}/api/video-sources/multi-feed/start",
        api_token=api_token,
        payload={"source_ids": source_ids},
    )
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
        f"running_count={health.get('running_count')!r} healthy_count={health.get('healthy_count')!r}"
    )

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
                print(f"NEXT: latest frame not available yet for source_id={source_id}")
                continue
            raise
        print(
            "PASS: latest frame endpoint returned "
            f"source_id={source_id} frame_index={frame.get('frame_index')!r}"
        )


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
