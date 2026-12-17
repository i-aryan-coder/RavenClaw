import json

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.runtime import router as runtime_router
from app.core.config import settings
from app.services.rtsp_runtime_config import build_rtsp_runtime_preview


def test_rtsp_runtime_preview_redacts_credentials_and_query_tokens() -> None:
    preview = build_rtsp_runtime_preview(
        json.dumps(
            [
                {
                    "name": "Drone Alpha",
                    "uri": "rtsp://user:password@example.test/live/traffic?token=secret&channel=1",
                },
                {"name": "Drone Bravo", "uri": "rtsps://example.test:8554/live/people"},
                {"name": "Drone Charlie", "uri": "rtsp://example.test/live/objects"},
            ]
        )
    )

    assert preview.configured is True
    assert preview.source_count == 3
    assert preview.valid_count == 3
    assert preview.issues == []
    assert preview.items[0].uri_redacted == "rtsp://example.test/live/traffic?token=%3Credacted%3E&channel=%3Credacted%3E"
    assert "secret" not in preview.model_dump_json()
    assert "password" not in preview.model_dump_json()


def test_rtsp_runtime_preview_reports_invalid_entries_without_writing_sources() -> None:
    preview = build_rtsp_runtime_preview(
        json.dumps(
            [
                {"name": "Drone Alpha", "uri": "https://example.test/not-rtsp"},
                {"name": "Drone Alpha", "uri": "rtsp://example.test/duplicate"},
            ]
        )
    )

    assert preview.configured is True
    assert preview.source_count == 2
    assert preview.valid_count == 0
    assert "Configure at least 3 RTSP sources" in preview.issues[0]
    assert any("rtsp:// or rtsps://" in issue for issue in preview.items[0].issues)
    assert "duplicate names" in preview.items[1].issues[0]


def test_rtsp_runtime_preview_endpoint_is_api_key_protected(monkeypatch) -> None:
    monkeypatch.setattr(settings, "api_access_token", "x" * 32)
    monkeypatch.setattr(
        settings,
        "rtsp_sources_json",
        json.dumps(
            [
                {"name": "Drone Alpha", "uri": "rtsp://example.test/alpha?token=secret"},
                {"name": "Drone Bravo", "uri": "rtsp://example.test/bravo"},
                {"name": "Drone Charlie", "uri": "rtsp://example.test/charlie"},
            ]
        ),
    )
    app = FastAPI()
    app.include_router(runtime_router, prefix="/api")
    client = TestClient(app)

    unauthorized = client.get("/api/runtime/rtsp-sources/preview")
    authorized = client.get(
        "/api/runtime/rtsp-sources/preview", headers={"X-API-Key": "x" * 32}
    )

    assert unauthorized.status_code == 401
    assert authorized.status_code == 200
    payload = authorized.json()
    assert payload["valid_count"] == 3
    assert "secret" not in authorized.text
