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
