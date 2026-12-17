import json
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.runtime import router as runtime_router
from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db
from app.models import VideoSource
from app.services.rtsp_runtime_config import build_rtsp_runtime_preview


@pytest.fixture()
def runtime_client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    monkeypatch.setattr(settings, "api_access_token", "x" * 32)
    monkeypatch.setattr(settings, "default_frame_sample_rate", 1.0)
    app = FastAPI()
    app.include_router(runtime_router, prefix="/api")
    app.state.testing_session = testing_session

    def override_get_db() -> Iterator[Session]:
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)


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


def test_rtsp_runtime_import_creates_sources_without_leaking_tokens(
    runtime_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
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

    response = runtime_client.post(
        "/api/runtime/rtsp-sources/import", headers={"X-API-Key": "x" * 32}
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["imported_count"] == 3
    assert payload["created_count"] == 3
    assert payload["updated_count"] == 0
    assert "secret" not in response.text
    with runtime_client.app.state.testing_session() as db:
        sources = list(db.scalars(select(VideoSource).order_by(VideoSource.name)).all())
    assert [source.name for source in sources] == ["Drone Alpha", "Drone Bravo", "Drone Charlie"]
    assert all(source.source_type == "rtsp" for source in sources)
    assert sources[0].uri == "rtsp://example.test/alpha?token=secret"


def test_rtsp_runtime_import_updates_existing_source_by_name(
    runtime_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    with runtime_client.app.state.testing_session() as db:
        existing_source = VideoSource(
            name="Drone Alpha",
            source_type="file",
            uri="old.mp4",
            status="error",
            last_error="previous failure",
        )
        db.add(existing_source)
        db.commit()
        existing_source_id = existing_source.id
    monkeypatch.setattr(
        settings,
        "rtsp_sources_json",
        json.dumps(
            [
                {"name": "Drone Alpha", "uri": "rtsp://example.test/alpha?token=new-secret"},
                {"name": "Drone Bravo", "uri": "rtsp://example.test/bravo"},
                {"name": "Drone Charlie", "uri": "rtsp://example.test/charlie"},
            ]
        ),
    )

    response = runtime_client.post(
        "/api/runtime/rtsp-sources/import", headers={"X-API-Key": "x" * 32}
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["created_count"] == 2
    assert payload["updated_count"] == 1
    assert payload["items"][0]["source_id"] == existing_source_id
    assert "new-secret" not in response.text
    with runtime_client.app.state.testing_session() as db:
        updated_source = db.get(VideoSource, existing_source_id)
        assert updated_source is not None
        assert updated_source.source_type == "rtsp"
        assert updated_source.uri == "rtsp://example.test/alpha?token=new-secret"
        assert updated_source.status == "registered"
        assert updated_source.last_error is None


def test_rtsp_runtime_import_rejects_invalid_preview_without_partial_writes(
    runtime_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        settings,
        "rtsp_sources_json",
        json.dumps(
            [
                {"name": "Drone Alpha", "uri": "https://example.test/not-rtsp"},
                {"name": "Drone Bravo", "uri": "rtsp://example.test/bravo"},
            ]
        ),
    )

    response = runtime_client.post(
        "/api/runtime/rtsp-sources/import", headers={"X-API-Key": "x" * 32}
    )

    assert response.status_code == 400
    assert "Configure at least 3 RTSP sources" in response.text
    with runtime_client.app.state.testing_session() as db:
        assert db.scalar(select(VideoSource)) is None


def test_rtsp_runtime_import_refuses_to_update_running_sources(
    runtime_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    with runtime_client.app.state.testing_session() as db:
        source = VideoSource(
            name="Drone Alpha",
            source_type="rtsp",
            uri="rtsp://example.test/original",
            status="running",
        )
        db.add(source)
        db.commit()
        source_id = source.id
    monkeypatch.setattr(
        settings,
        "rtsp_sources_json",
        json.dumps(
            [
                {"name": "Drone Alpha", "uri": "rtsp://example.test/updated"},
                {"name": "Drone Bravo", "uri": "rtsp://example.test/bravo"},
                {"name": "Drone Charlie", "uri": "rtsp://example.test/charlie"},
            ]
        ),
    )

    response = runtime_client.post(
        "/api/runtime/rtsp-sources/import", headers={"X-API-Key": "x" * 32}
    )

    assert response.status_code == 409
    assert "Stop running RTSP sources" in response.text
    with runtime_client.app.state.testing_session() as db:
        unchanged_source = db.get(VideoSource, source_id)
        assert unchanged_source is not None
        assert unchanged_source.uri == "rtsp://example.test/original"
