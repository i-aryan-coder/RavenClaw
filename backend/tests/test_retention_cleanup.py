from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.maintenance import router as maintenance_router
from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db
from app.models import AuditEvent, ProcessingJob, VideoFrame, VideoSource
from app.services.retention_cleanup import run_retention_cleanup


@pytest.fixture()
def testing_session() -> Iterator[sessionmaker[Session]]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    yield sessionmaker(bind=engine, autoflush=False, autocommit=False)


@pytest.fixture()
def maintenance_client(
    testing_session: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    monkeypatch.setattr(settings, "api_access_token", "x" * 32)
    app = FastAPI()
    app.include_router(maintenance_router, prefix="/api")

    def override_get_db() -> Iterator[Session]:
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)


def test_retention_cleanup_prunes_old_frames_and_files(
    testing_session: sessionmaker[Session], tmp_path: Path
) -> None:
    old_file = tmp_path / "old.jpg"
    recent_file = tmp_path / "recent.jpg"
    old_file.write_bytes(b"old")
    recent_file.write_bytes(b"recent")
    source_id = _seed_source_with_frames(
        testing_session,
        "Drone Alpha",
        old_storage_uri=str(old_file),
        recent_storage_uri=str(recent_file),
    )

    with testing_session() as db:
        response = run_retention_cleanup(db, retention_hours=24, actor="test-suite")

    assert response.source_count == 1
    assert response.total_pruned_frames == 1
    assert response.total_deleted_files == 1
    assert response.total_missing_files == 0
    assert response.job.status == "completed"
    assert response.job.job_type == "frame_retention_cleanup"
    assert old_file.exists() is False
    assert recent_file.exists() is True
    with testing_session() as db:
        remaining_frames = list(db.scalars(select(VideoFrame)).all())
        source = db.get(VideoSource, source_id)
        audit_event = db.scalars(select(AuditEvent)).one()

    assert len(remaining_frames) == 1
    assert remaining_frames[0].storage_uri == str(recent_file)
    assert source is not None
    assert source.extracted_frame_count == 1
    assert audit_event.action == "retention_cleanup_completed"


def test_retention_cleanup_tolerates_missing_frame_files(
    testing_session: sessionmaker[Session], tmp_path: Path
) -> None:
    missing_file = tmp_path / "missing.jpg"
    recent_file = tmp_path / "recent.jpg"
    recent_file.write_bytes(b"recent")
    _seed_source_with_frames(
        testing_session,
        "Drone Alpha",
        old_storage_uri=str(missing_file),
        recent_storage_uri=str(recent_file),
    )

    with testing_session() as db:
        response = run_retention_cleanup(db, retention_hours=24)

    assert response.total_pruned_frames == 1
    assert response.total_deleted_files == 0
    assert response.total_missing_files == 1
    with testing_session() as db:
        missing_frame = db.scalar(
            select(VideoFrame).where(VideoFrame.storage_uri == str(missing_file))
        )
        recent_frame = db.scalar(
            select(VideoFrame).where(VideoFrame.storage_uri == str(recent_file))
        )

    assert missing_frame is None
    assert recent_frame is not None


def test_retention_cleanup_limits_to_selected_sources(
    testing_session: sessionmaker[Session], tmp_path: Path
) -> None:
    selected_file = tmp_path / "selected-old.jpg"
    other_file = tmp_path / "other-old.jpg"
    selected_file.write_bytes(b"selected")
    other_file.write_bytes(b"other")
    selected_source_id = _seed_source_with_old_frame(
        testing_session, "Drone Alpha", storage_uri=str(selected_file)
    )
    _seed_source_with_old_frame(testing_session, "Drone Bravo", storage_uri=str(other_file))

    with testing_session() as db:
        response = run_retention_cleanup(db, retention_hours=24, source_ids=[selected_source_id])

    assert response.source_count == 1
    assert response.total_pruned_frames == 1
    assert selected_file.exists() is False
    assert other_file.exists() is True
    with testing_session() as db:
        other_frame = db.scalar(
            select(VideoFrame).where(VideoFrame.storage_uri == str(other_file))
        )

    assert other_frame is not None


def test_retention_cleanup_endpoint_requires_api_key(maintenance_client: TestClient) -> None:
    response = maintenance_client.post("/api/maintenance/retention/cleanup", json={})

    assert response.status_code == 401


def test_retention_cleanup_endpoint_returns_job_and_safety_boundary(
    maintenance_client: TestClient, testing_session: sessionmaker[Session], tmp_path: Path
) -> None:
    old_file = tmp_path / "old.jpg"
    old_file.write_bytes(b"old")
    _seed_source_with_old_frame(testing_session, "Drone Alpha", storage_uri=str(old_file))

    response = maintenance_client.post(
        "/api/maintenance/retention/cleanup",
        headers={"X-API-Key": "x" * 32},
        json={"retention_hours": 24, "actor": "operator"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_pruned_frames"] == 1
    assert payload["job"]["status"] == "completed"
    assert payload["job"]["job_type"] == "frame_retention_cleanup"
    assert "evidence" in payload["safety_boundary"]
    with testing_session() as db:
        assert db.scalar(select(ProcessingJob)).status == "completed"


def _seed_source_with_frames(
    testing_session: sessionmaker[Session],
    name: str,
    *,
    old_storage_uri: str,
    recent_storage_uri: str,
) -> str:
    with testing_session() as db:
        source = VideoSource(
            name=name,
            source_type="rtsp",
            uri="rtsp://example.test/stream",
            extracted_frame_count=2,
        )
        db.add(source)
        db.flush()
        db.add_all(
            [
                VideoFrame(
                    source_id=source.id,
                    frame_index=1,
                    timestamp_seconds=1.0,
                    storage_uri=old_storage_uri,
                    width=64,
                    height=48,
                    created_at=datetime.now(UTC) - timedelta(hours=25),
                ),
                VideoFrame(
                    source_id=source.id,
                    frame_index=2,
                    timestamp_seconds=2.0,
                    storage_uri=recent_storage_uri,
                    width=64,
                    height=48,
                    created_at=datetime.now(UTC) - timedelta(hours=1),
                ),
            ]
        )
        db.commit()
        return source.id


def _seed_source_with_old_frame(
    testing_session: sessionmaker[Session], name: str, *, storage_uri: str
) -> str:
    with testing_session() as db:
        source = VideoSource(
            name=name,
            source_type="rtsp",
            uri="rtsp://example.test/stream",
            extracted_frame_count=1,
        )
        db.add(source)
        db.flush()
        db.add(
            VideoFrame(
                source_id=source.id,
                frame_index=1,
                timestamp_seconds=1.0,
                storage_uri=storage_uri,
                width=64,
                height=48,
                created_at=datetime.now(UTC) - timedelta(hours=25),
            )
        )
        db.commit()
        return source.id
