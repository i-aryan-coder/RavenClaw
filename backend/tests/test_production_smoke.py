from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType


def load_smoke_module() -> ModuleType:
    script_path = Path(__file__).resolve().parents[2] / "scripts" / "run_local_production_smoke.py"
    spec = importlib.util.spec_from_file_location("run_local_production_smoke", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def create_required_files(root: Path) -> None:
    (root / "backend").mkdir()
    (root / "frontend" / "e2e").mkdir(parents=True)
    (root / "docker-compose.prod.yml").write_text("services: {}\n", encoding="utf-8")
    (root / "backend" / ".env.production.example").write_text(
        "APP_ENV=production\n", encoding="utf-8"
    )
    (root / "backend" / "alembic.ini").write_text("[alembic]\n", encoding="utf-8")
    (root / "frontend" / "package.json").write_text(
        '{"scripts":{"test:e2e":"playwright test"}}', encoding="utf-8"
    )
    (root / "frontend" / "e2e" / "dashboard-smoke.spec.ts").write_text(
        "test();\n", encoding="utf-8"
    )


def test_preflight_allows_missing_runtime_secrets(tmp_path: Path, monkeypatch) -> None:
    smoke = load_smoke_module()
    create_required_files(tmp_path)
    monkeypatch.setattr(
        smoke.shutil, "which", lambda command: "docker" if command == "docker" else None
    )

    issues = smoke.collect_preflight_issues(tmp_path, require_runtime_secrets=False, env={})

    assert issues == []


def test_preflight_rejects_invalid_rtsp_sources_json_when_configured(
    tmp_path: Path, monkeypatch
) -> None:
    smoke = load_smoke_module()
    create_required_files(tmp_path)
    monkeypatch.setattr(
        smoke.shutil, "which", lambda command: "docker" if command == "docker" else None
    )

    issues = smoke.collect_preflight_issues(
        tmp_path,
        require_runtime_secrets=False,
        env={
            "RTSP_SOURCES_JSON": '[{"name":"Drone Alpha","uri":"https://example.test/not-rtsp"}]'
        },
    )

    assert "Configure at least 3 RTSP sources for MVP field validation." in issues
    assert "RTSP source 1: RTSP URI must use rtsp:// or rtsps://." in issues


def test_rtsp_preflight_report_prints_counts_without_urls(capsys) -> None:
    smoke = load_smoke_module()

    smoke.print_rtsp_preflight_report(
        {
            "RTSP_SOURCES_JSON": (
                '[{"name":"Drone Alpha","uri":"rtsp://user:secret@example.test/alpha?token=private"},'
                '{"name":"Drone Bravo","uri":"rtsp://example.test/bravo"},'
                '{"name":"Drone Charlie","uri":"rtsps://example.test/charlie"}]'
            )
        }
    )

    output = capsys.readouterr().out
    assert "configured_count=3" in output
    assert "valid_count=3" in output
    assert "Drone Alpha" in output
    assert "example.test" not in output
    assert "secret" not in output
    assert "token=private" not in output


def test_full_smoke_requires_runtime_secrets(tmp_path: Path, monkeypatch) -> None:
    smoke = load_smoke_module()
    create_required_files(tmp_path)
    monkeypatch.setattr(
        smoke.shutil, "which", lambda command: "docker" if command == "docker" else None
    )

    issues = smoke.collect_preflight_issues(tmp_path, require_runtime_secrets=True, env={})

    assert "POSTGRES_PASSWORD must be set outside source control." in issues
    assert "API_ACCESS_TOKEN must be set outside source control." in issues


def test_short_api_token_is_rejected() -> None:
    smoke = load_smoke_module()

    issues = smoke.validate_runtime_secrets(
        smoke.RuntimeSecrets(api_token="short-token", postgres_password="local-password")
    )

    assert "API_ACCESS_TOKEN must be at least 32 characters." in issues


def test_safe_env_snapshot_redacts_sensitive_values() -> None:
    smoke = load_smoke_module()

    snapshot = smoke.safe_env_snapshot(
        {
            "API_ACCESS_TOKEN": "a" * 32,
            "POSTGRES_PASSWORD": "private-password",
            "RTSP_SOURCES_JSON": "rtsp://example.local/private",
        }
    )

    assert snapshot == {
        "API_ACCESS_TOKEN": "<set:32 chars>",
        "POSTGRES_PASSWORD": "<set:16 chars>",
        "RTSP_SOURCES_JSON": "<set:28 chars>",
    }


def test_rtsp_runtime_smoke_skips_without_config(capsys) -> None:
    smoke = load_smoke_module()

    smoke.run_rtsp_runtime_smoke("http://localhost:8080", api_token="a" * 32, env={})

    assert "RTSP runtime smoke skipped" in capsys.readouterr().out


def test_rtsp_runtime_smoke_uses_redacted_counts_without_printing_urls(monkeypatch, capsys) -> None:
    smoke = load_smoke_module()
    calls: list[tuple[str, str]] = []

    def fake_request_json(method: str, url: str, **kwargs):
        calls.append((method, url))
        if url.endswith("/api/runtime/rtsp-sources/preview"):
            return {"source_count": 1, "valid_count": 1}
        if url.endswith("/api/runtime/rtsp-sources/import"):
            return {"imported_count": 1, "items": [{"source_id": "source-1"}]}
        if url.endswith("/api/video-sources/multi-feed/start"):
            return {"requested_count": 1, "affected_count": 1}
        if url.endswith("/api/video-sources/multi-feed/health"):
            return {
                "running_count": 1,
                "healthy_count": 0,
                "stale_count": 1,
                "pending_count": 0,
                "error_count": 0,
                "items": [
                    {
                        "id": "source-1",
                        "name": "Drone Alpha",
                        "uri": "rtsp://user:secret@example.invalid/live?token=sensitive-token",
                        "status": "running",
                        "last_error": "sensitive-token sensitive-fragment",
                        "health_status": "stale",
                        "latest_frame_at": "2026-01-01T00:00:00Z",
                        "health_diagnostic": {
                            "state": "stale",
                            "summary": "Stale latest frame",
                            "operator_next_step": "Confirm capture worker and private stream reachability.",
                            "action_required": True,
                        },
                    }
                ],
            }
        if url.endswith("/api/video-sources/source-1/frames/latest"):
            return {"frame_index": 7}
        if url.endswith("/api/video-sources/multi-feed/stop"):
            return {"requested_count": 1, "affected_count": 1}
        raise AssertionError(f"unexpected URL: {url}")

    monkeypatch.setattr(smoke, "request_json", fake_request_json)

    smoke.run_rtsp_runtime_smoke(
        "http://localhost:8080",
        api_token="a" * 32,
        env={"RTSP_SOURCES_JSON": "rtsp://example.invalid/sensitive-token"},
    )

    output = capsys.readouterr().out
    assert "valid_count=1" in output
    assert "RTSP health checklist" in output
    assert "Drone Alpha" in output
    assert "frame_index=7" in output
    assert "stale feeds need latest-frame troubleshooting" in output
    assert "example.invalid" not in output
    assert "sensitive-token" not in output
    assert "sensitive-fragment" not in output
    assert calls == [
        ("GET", "http://localhost:8080/api/runtime/rtsp-sources/preview"),
        ("POST", "http://localhost:8080/api/runtime/rtsp-sources/import"),
        ("POST", "http://localhost:8080/api/video-sources/multi-feed/start"),
        ("GET", "http://localhost:8080/api/video-sources/multi-feed/health"),
        ("GET", "http://localhost:8080/api/video-sources/source-1/frames/latest"),
        ("POST", "http://localhost:8080/api/video-sources/multi-feed/stop"),
    ]


def test_rtsp_health_checklist_reports_operator_actions_without_sensitive_fields(capsys) -> None:
    smoke = load_smoke_module()

    smoke.print_rtsp_health_checklist(
        {
            "items": [
                {
                    "id": "source-ready",
                    "name": "Ready Feed",
                    "uri": "rtsp://user:secret@example.test/ready?token=private",
                    "status": "running",
                    "health_status": "healthy",
                    "latest_frame_at": "2026-01-01T00:00:00Z",
                    "health_diagnostic": {
                        "state": "ready",
                        "summary": "Latest-frame evidence current",
                        "operator_next_step": "Continue analyst review.",
                        "action_required": False,
                    },
                },
                {
                    "id": "source-pending",
                    "name": "Pending Feed",
                    "uri": "rtsp://example.test/pending?token=sensitive-token",
                    "status": "running",
                    "health_status": "pending",
                    "latest_frame_at": None,
                    "last_error": "sensitive-fragment",
                    "health_diagnostic": {
                        "state": "warming_up",
                        "summary": "Stream warming up",
                        "operator_next_step": "Wait one refresh cycle, then check processing jobs.",
                        "action_required": True,
                    },
                },
            ]
        }
    )

    output = capsys.readouterr().out
    assert "PASS: RTSP source 1" in output
    assert "FAIL: RTSP source 2" in output
    assert "latest_frame_count=1" in output
    assert "action_required_count=1" in output
    assert "Wait one refresh cycle" in output
    assert "rtsp://" not in output
    assert "secret" not in output
    assert "sensitive-token" not in output
    assert "sensitive-fragment" not in output
