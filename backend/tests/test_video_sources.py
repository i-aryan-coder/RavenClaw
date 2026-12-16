from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.video_sources import router as video_sources_router
from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db
from app.services import frame_extractor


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
    monkeypatch.setattr(frame_extractor, "SessionLocal", testing_session)

    app = FastAPI()
    app.include_router(video_sources_router, prefix="/api")

    def override_get_db() -> Session:
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def create_tiny_video(path: Path) -> None:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 4, (32, 32))
    for frame_index in range(8):
        frame = np.full((32, 32, 3), frame_index * 20, dtype=np.uint8)
        writer.write(frame)
    writer.release()


def test_create_source_requires_existing_file(client: TestClient) -> None:
    response = client.post(
        "/api/video-sources",
        json={"name": "Missing", "source_type": "file", "uri": "missing.mp4"},
    )

    assert response.status_code == 400


def test_create_source_and_extract_frames(client: TestClient, tmp_path: Path) -> None:
    video_path = tmp_path / "sample.mp4"
    create_tiny_video(video_path)

    create_response = client.post(
        "/api/video-sources",
        json={
            "name": "Tiny Sample",
            "source_type": "file",
            "uri": str(video_path),
            "frame_sample_rate": 2,
        },
    )
    assert create_response.status_code == 201
    source_id = create_response.json()["id"]

    start_response = client.post(f"/api/video-sources/{source_id}/start")
    assert start_response.status_code == 200

    source_response = client.get(f"/api/video-sources/{source_id}")
    assert source_response.status_code == 200
    assert source_response.json()["status"] == "completed"
    assert source_response.json()["extracted_frame_count"] > 0

    frames_response = client.get(f"/api/video-sources/{source_id}/frames")
    assert frames_response.status_code == 200
    assert len(frames_response.json()["items"]) > 0

