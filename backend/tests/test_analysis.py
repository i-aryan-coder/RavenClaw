import json
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.analysis import router as analysis_router
from app.api.audit import router as audit_router
from app.api.detections import router as detections_router
from app.api.reports import router as reports_router
from app.api.video_sources import router as video_sources_router
from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db
from app.models import HistoricalRecord, VideoSource, VisualObservation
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
    app.include_router(analysis_router, prefix="/api")
    app.include_router(audit_router, prefix="/api")
    app.include_router(reports_router, prefix="/api")

    def override_get_db() -> Session:
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def create_review_video(path: Path) -> None:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 4, (96, 64))
    for _ in range(4):
        frame = np.zeros((64, 96, 3), dtype=np.uint8)
        cv2.rectangle(frame, (16, 20), (76, 42), (255, 255, 255), -1)
        writer.write(frame)
    writer.release()


def create_observation(client: TestClient, tmp_path: Path) -> dict[str, object]:
    video_path = tmp_path / "sample.mp4"
    create_review_video(video_path)
    source_response = client.post(
        "/api/video-sources",
        json={
            "name": "Review Sample",
            "source_type": "file",
            "uri": str(video_path),
            "frame_sample_rate": 2,
        },
    )
    source_id = source_response.json()["id"]
    client.post(f"/api/video-sources/{source_id}/start")
    client.post(
        f"/api/video-sources/{source_id}/detections/runs",
        json={"frame_limit": 1, "confidence_threshold": 0.35},
    )
    observations_response = client.get(f"/api/video-sources/{source_id}/detections/observations")
    return observations_response.json()["items"][0]


def seed_private_report_references(
    client: TestClient, source_id: str, observation_id: str, record_id: str
) -> dict[str, str]:
    private_values = {
        "source_uri": "rtsp://report:super-secret@camera.local/private-feed",
        "observation_evidence_uri": "C:\\private\\maven\\frames\\report-frame.jpg",
        "historical_source_reference": "\\\\secure-share\\maven\\reports\\record.json",
    }
    override = client.app.dependency_overrides[get_db]
    db_generator = override()
    db = next(db_generator)
    try:
        source = db.get(VideoSource, source_id)
        observation = db.get(VisualObservation, observation_id)
        record = db.get(HistoricalRecord, record_id)
        assert source is not None
        assert observation is not None
        assert record is not None
        source.uri = private_values["source_uri"]
        observation.evidence_uri = private_values["observation_evidence_uri"]
        record.source_reference = private_values["historical_source_reference"]
        db.commit()
    finally:
        db.close()
    return private_values


def test_observation_verification_and_annotation(client: TestClient, tmp_path: Path) -> None:
    observation = create_observation(client, tmp_path)
    observation_id = observation["id"]

    verification_response = client.patch(
        f"/api/observations/{observation_id}", json={"verification_status": "verified"}
    )
    assert verification_response.status_code == 200
    assert verification_response.json()["verification_status"] == "verified"

    annotation_response = client.post(
        f"/api/observations/{observation_id}/annotations",
        json={"analyst_name": "Reviewer", "note": "Confirmed against source frame."},
    )
    assert annotation_response.status_code == 201

    annotations_response = client.get(f"/api/observations/{observation_id}/annotations")
    assert annotations_response.status_code == 200
    assert annotations_response.json()["items"][0]["note"] == "Confirmed against source frame."

    audit_response = client.get(
        "/api/audit/events",
        params={"resource_type": "visual_observation", "resource_id": observation_id},
    )
    assert audit_response.status_code == 200
    audit_events = audit_response.json()["items"]
    assert len(audit_events) == 1
    assert audit_events[0]["action"] == "observation_verification_updated"
    assert audit_events[0]["details"]["verification_status"] == "verified"

    annotation_id = annotation_response.json()["id"]
    annotation_audit_response = client.get(
        "/api/audit/events",
        params={"action": "observation_annotation_created", "resource_id": annotation_id},
    )
    assert annotation_audit_response.status_code == 200
    annotation_events = annotation_audit_response.json()["items"]
    assert len(annotation_events) == 1
    assert annotation_events[0]["actor"] == "Reviewer"
    assert annotation_events[0]["details"]["observation_id"] == observation_id


def test_historical_context_matches_safe_category(client: TestClient, tmp_path: Path) -> None:
    observation = create_observation(client, tmp_path)
    observation_id = observation["id"]
    category = observation["category"]

    record_response = client.post(
        "/api/historical-records",
        json={
            "title": "Previous verified visual pattern",
            "description": "Synthetic prior record for analyst comparison.",
            "category": category,
            "confidence": 0.8,
            "verification_status": "verified",
            "synthetic_location": "Training Sector A",
            "source_reference": "academic-sample",
        },
    )
    assert record_response.status_code == 201

    context_response = client.get(f"/api/observations/{observation_id}/historical-context")
    assert context_response.status_code == 200
    records = context_response.json()["historical_records"]
    assert len(records) == 1
    assert records[0]["category"] == category


def test_report_generation_is_evidence_grounded(client: TestClient, tmp_path: Path) -> None:
    observation = create_observation(client, tmp_path)
    source_id = observation["source_id"]
    observation_id = observation["id"]
    category = observation["category"]

    client.patch(f"/api/observations/{observation_id}", json={"verification_status": "verified"})
    annotation_response = client.post(
        f"/api/observations/{observation_id}/annotations",
        json={"analyst_name": "Reviewer", "note": "Visible in extracted source frame."},
    )
    record_response = client.post(
        "/api/historical-records",
        json={
            "title": "Prior synthetic context",
            "description": "Previous analyst-reviewed pattern in synthetic data.",
            "category": category,
            "confidence": 0.9,
            "verification_status": "verified",
            "source_reference": "academic-fixture",
        },
    )
    private_values = seed_private_report_references(
        client, source_id, observation_id, record_response.json()["id"]
    )

    report_response = client.post(
        "/api/reports/generate",
        json={
            "source_id": source_id,
            "include_unverified": False,
            "max_observations": 10,
            "max_historical_records": 5,
        },
    )

    assert report_response.status_code == 201
    report = report_response.json()
    report_text = json.dumps(report)
    for raw_value in private_values.values():
        assert raw_value not in report_text
    evidence_ids = {item["id"] for item in report["evidence"]}
    evidence_by_id = {item["id"]: item for item in report["evidence"]}
    assert report["observation_count"] == 1
    assert report["verified_observation_count"] == 1
    assert report["historical_record_count"] == 1
    assert observation_id in evidence_ids
    assert annotation_response.json()["id"] in evidence_ids
    assert record_response.json()["id"] in evidence_ids
    assert evidence_by_id[observation_id]["reference"] == f"observation:{observation_id}"
    assert evidence_by_id[record_response.json()["id"]]["reference"] == (
        f"historical_record:{record_response.json()['id']}"
    )
    assert "do not prove intent" in report["historical_context"]
    assert "human analyst review" in report["uncertainty_notes"]
