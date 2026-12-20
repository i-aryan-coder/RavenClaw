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
from app.models import DetectionRun, VideoFrame, VideoSource, VisualObservation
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
    app.state.testing_session = testing_session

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


def create_evaluation_fixture(client: TestClient) -> tuple[str, str, str]:
    session_factory = client.app.state.testing_session
    with session_factory() as db:
        source = VideoSource(
            name="Evaluation Sample",
            source_type="file",
            uri="sample.mp4",
            status="completed",
            frame_count=2,
            extracted_frame_count=2,
        )
        db.add(source)
        db.flush()
        frames = [
            VideoFrame(
                source_id=source.id,
                frame_index=index,
                timestamp_seconds=float(index),
                storage_uri=None,
                width=96,
                height=64,
            )
            for index in range(2)
        ]
        db.add_all(frames)
        baseline_run = DetectionRun(
            source_id=source.id,
            detector_name="baseline_cv",
            detector_version="0.1.0",
            requested_confidence_threshold=0.41,
            requested_frame_limit=2,
            status="completed",
            total_frames=2,
            processed_frames=2,
            detection_count=4,
        )
        yolo_run = DetectionRun(
            source_id=source.id,
            detector_name="yolo",
            detector_version="ultralytics-yolo",
            requested_confidence_threshold=0.82,
            requested_frame_limit=1,
            status="error",
            total_frames=1,
            processed_frames=0,
            detection_count=0,
            last_error="YOLO detector requires YOLO_MODEL_PATH to be configured.",
        )
        db.add_all([baseline_run, yolo_run])
        db.flush()
        observations = [
            VisualObservation(
                run_id=baseline_run.id,
                source_id=source.id,
                frame_id=frames[0].id,
                frame_index=0,
                timestamp_seconds=0.0,
                category="vehicle_like",
                label="Vehicle-like object",
                confidence=0.9,
                bbox_x=0.1,
                bbox_y=0.1,
                bbox_width=0.4,
                bbox_height=0.3,
                verification_status="verified",
            ),
            VisualObservation(
                run_id=baseline_run.id,
                source_id=source.id,
                frame_id=frames[0].id,
                frame_index=0,
                timestamp_seconds=0.2,
                category="vehicle_like",
                label="Vehicle-like object",
                confidence=0.62,
                bbox_x=0.2,
                bbox_y=0.2,
                bbox_width=0.3,
                bbox_height=0.2,
                verification_status="rejected",
            ),
            VisualObservation(
                run_id=baseline_run.id,
                source_id=source.id,
                frame_id=frames[1].id,
                frame_index=1,
                timestamp_seconds=1.0,
                category="person_like",
                label="Person-like object",
                confidence=0.42,
                bbox_x=0.3,
                bbox_y=0.2,
                bbox_width=0.1,
                bbox_height=0.3,
                verification_status="needs_review",
            ),
            VisualObservation(
                run_id=baseline_run.id,
                source_id=source.id,
                frame_id=frames[1].id,
                frame_index=1,
                timestamp_seconds=1.5,
                category="unknown_object",
                label="Unclassified visual object",
                confidence=0.35,
                bbox_x=0.4,
                bbox_y=0.4,
                bbox_width=0.1,
                bbox_height=0.1,
                verification_status="unverified",
            ),
        ]
        db.add_all(observations)
        db.commit()
        return source.id, baseline_run.id, yolo_run.id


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
    run_payload = run_response.json()["run"]
    assert run_payload["status"] == "queued"
    assert run_payload["requested_confidence_threshold"] == 0.35
    assert run_payload["requested_frame_limit"] == 2

    runs_response = client.get(f"/api/video-sources/{source_id}/detections/runs")
    assert runs_response.status_code == 200
    completed_run = runs_response.json()["items"][0]
    assert completed_run["status"] == "completed"
    assert completed_run["detection_count"] > 0
    assert completed_run["requested_confidence_threshold"] == 0.35
    assert completed_run["requested_frame_limit"] == 2

    observations_response = client.get(f"/api/video-sources/{source_id}/detections/observations")
    assert observations_response.status_code == 200
    observations = observations_response.json()["items"]
    assert observations
    assert observations[0]["category"] in {"vehicle_like", "person_like", "unknown_object"}
    assert observations[0]["verification_status"] == "unverified"

    summary_response = client.get(f"/api/video-sources/{source_id}/detections/summary")
    assert summary_response.status_code == 200
    assert summary_response.json()["total_observations"] == len(observations)

    report_response = client.get(
        f"/api/video-sources/{source_id}/detections/evaluation-report"
        f"?run_id={completed_run['id']}"
    )
    assert report_response.status_code == 200
    assert report_response.json()["detector_config"] == {
        "confidence_threshold": 0.35,
        "frame_limit": 2,
    }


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


def test_detection_evaluation_report_summarizes_review_metrics(client: TestClient) -> None:
    source_id, baseline_run_id, _ = create_evaluation_fixture(client)

    response = client.get(
        f"/api/video-sources/{source_id}/detections/evaluation-report?run_id={baseline_run_id}"
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["source_id"] == source_id
    assert payload["selected_run_id"] == baseline_run_id
    assert payload["detector_name"] == "baseline_cv"
    assert payload["detector_config"] == {"confidence_threshold": 0.41, "frame_limit": 2}
    assert payload["run_status"] == "completed"
    assert payload["total_frames"] == 2
    assert payload["processed_frames"] == 2
    assert payload["observation_count"] == 4
    assert payload["category_counts"] == [
        {"name": "vehicle_like", "count": 2},
        {"name": "person_like", "count": 1},
        {"name": "unknown_object", "count": 1},
    ]
    assert payload["confidence"] == {
        "min_confidence": 0.35,
        "max_confidence": 0.9,
        "average_confidence": 0.5725,
    }
    assert payload["verification_counts"] == {
        "unverified": 1,
        "needs_review": 1,
        "verified": 1,
        "rejected": 1,
    }
    assert payload["review_coverage_percent"] == 75.0
    assert payload["low_confidence_threshold"] == 0.5
    assert payload["low_confidence_count"] == 2
    assert payload["confidence_bands"] == [
        {"name": "low_lt_0_50", "count": 2},
        {"name": "medium_0_50_to_0_74", "count": 1},
        {"name": "high_gte_0_75", "count": 1},
    ]
    assert any("unverified observations" in step for step in payload["recommended_review_steps"])
    assert any("false-positive patterns" in step for step in payload["recommended_review_steps"])
    assert "human evidence review only" in payload["safety_boundary"]
    assert "does not measure ground-truth accuracy" in payload["safety_boundary"]
    assert "hostile intent" in payload["safety_boundary"]
    assert "precision" not in response.text.lower()
    assert "recall" not in response.text.lower()


def test_detection_evaluation_report_filters_by_run_and_detector(client: TestClient) -> None:
    source_id, baseline_run_id, yolo_run_id = create_evaluation_fixture(client)

    yolo_response = client.get(
        f"/api/video-sources/{source_id}/detections/evaluation-report?detector_name=yolo"
    )
    baseline_response = client.get(
        f"/api/video-sources/{source_id}/detections/evaluation-report?run_id={baseline_run_id}"
    )
    mismatch_response = client.get(
        f"/api/video-sources/{source_id}/detections/evaluation-report"
        f"?run_id={yolo_run_id}&detector_name=baseline_cv"
    )

    assert yolo_response.status_code == 200
    yolo_payload = yolo_response.json()
    assert yolo_payload["selected_run_id"] == yolo_run_id
    assert yolo_payload["detector_name"] == "yolo"
    assert yolo_payload["detector_config"] == {"confidence_threshold": 0.82, "frame_limit": 1}
    assert yolo_payload["run_status"] == "error"
    assert yolo_payload["observation_count"] == 0
    assert any("detector configuration" in step for step in yolo_payload["recommended_review_steps"])
    assert baseline_response.status_code == 200
    assert baseline_response.json()["selected_run_id"] == baseline_run_id
    assert mismatch_response.status_code == 404


def test_detection_evaluation_report_handles_missing_data(client: TestClient) -> None:
    create_response = client.post(
        "/api/video-sources",
        json={"name": "No Runs", "source_type": "synthetic", "uri": "synthetic://empty"},
    )
    source_id = create_response.json()["id"]

    empty_response = client.get(f"/api/video-sources/{source_id}/detections/evaluation-report")
    missing_source_response = client.get("/api/video-sources/missing/detections/evaluation-report")
    missing_run_response = client.get(
        f"/api/video-sources/{source_id}/detections/evaluation-report?run_id=missing-run"
    )

    assert empty_response.status_code == 200
    payload = empty_response.json()
    assert payload["selected_run_id"] is None
    assert payload["detector_config"] == {"confidence_threshold": None, "frame_limit": None}
    assert payload["observation_count"] == 0
    assert payload["review_coverage_percent"] == 0.0
    assert payload["recommended_review_steps"] == [
        "Run detection on extracted frames before evaluating detector output for analyst review."
    ]
    assert missing_source_response.status_code == 404
    assert missing_run_response.status_code == 404
