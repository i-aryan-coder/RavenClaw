from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.detections import router as detections_router
from app.api.video_sources import router as video_sources_router
from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db
from app.services import baseline_detector, frame_extractor, yolo_detector


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    monkeypatch.setattr(settings, "data_root", str(tmp_path))
    monkeypatch.setattr(settings, "frame_output_root", str(tmp_path / "frames"))
    monkeypatch.setattr(settings, "yolo_model_path", None)
    monkeypatch.setattr(frame_extractor, "SessionLocal", testing_session)
    monkeypatch.setattr(baseline_detector, "SessionLocal", testing_session)
    monkeypatch.setattr(yolo_detector, "SessionLocal", testing_session)

    app = FastAPI()
    app.include_router(video_sources_router, prefix="/api")
    app.include_router(detections_router, prefix="/api")

    def override_get_db() -> Session:
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def create_detection_video(path: Path) -> None:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 4, (96, 64))
    for _ in range(4):
        frame = np.zeros((64, 96, 3), dtype=np.uint8)
        cv2.rectangle(frame, (16, 20), (76, 42), (255, 255, 255), -1)
        writer.write(frame)
    writer.release()


def test_detection_run_requires_extracted_frames(client: TestClient, tmp_path: Path) -> None:
    video_path = tmp_path / "sample.mp4"
    create_detection_video(video_path)

    create_response = client.post(
        "/api/video-sources",
        json={"name": "Sample", "source_type": "file", "uri": str(video_path)},
    )
    source_id = create_response.json()["id"]

    response = client.post(f"/api/video-sources/{source_id}/detections/runs", json={})

    assert response.status_code == 409


def test_detection_run_creates_safe_observations(client: TestClient, tmp_path: Path) -> None:
    video_path = tmp_path / "sample.mp4"
    create_detection_video(video_path)

    create_response = client.post(
        "/api/video-sources",
        json={
            "name": "Sample",
            "source_type": "file",
            "uri": str(video_path),
            "frame_sample_rate": 2,
        },
    )
    source_id = create_response.json()["id"]
    client.post(f"/api/video-sources/{source_id}/start")

    run_response = client.post(
        f"/api/video-sources/{source_id}/detections/runs",
        json={"frame_limit": 2, "confidence_threshold": 0.35},
    )
    assert run_response.status_code == 202
    assert run_response.json()["run"]["status"] == "queued"

    runs_response = client.get(f"/api/video-sources/{source_id}/detections/runs")
    assert runs_response.status_code == 200
    assert runs_response.json()["items"][0]["status"] == "completed"
    assert runs_response.json()["items"][0]["detection_count"] > 0

    observations_response = client.get(f"/api/video-sources/{source_id}/detections/observations")
    assert observations_response.status_code == 200
    observations = observations_response.json()["items"]
    assert observations
    assert observations[0]["category"] in {"vehicle_like", "person_like", "unknown_object"}
    assert observations[0]["verification_status"] == "unverified"

    summary_response = client.get(f"/api/video-sources/{source_id}/detections/summary")
    assert summary_response.status_code == 200
    assert summary_response.json()["total_observations"] == len(observations)


def test_yolo_detection_requires_configured_model(client: TestClient, tmp_path: Path) -> None:
    video_path = tmp_path / "sample.mp4"
    create_detection_video(video_path)

    create_response = client.post(
        "/api/video-sources",
        json={
            "name": "Sample",
            "source_type": "file",
            "uri": str(video_path),
            "frame_sample_rate": 2,
        },
    )
    source_id = create_response.json()["id"]
    client.post(f"/api/video-sources/{source_id}/start")

    run_response = client.post(
        f"/api/video-sources/{source_id}/detections/runs",
        json={"detector_name": "yolo", "frame_limit": 1, "confidence_threshold": 0.35},
    )

    assert run_response.status_code == 202
    runs_response = client.get(f"/api/video-sources/{source_id}/detections/runs")
    run = runs_response.json()["items"][0]
    assert run["status"] == "error"
    assert "YOLO_MODEL_PATH" in run["last_error"]
