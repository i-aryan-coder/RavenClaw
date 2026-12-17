import json
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.alerts import router as alerts_router
from app.api.metrics import router as metrics_router
from app.db.base import Base
from app.db.session import get_db
from app.models import AuditEvent, DetectionRun, VideoFrame, VideoSource, VisualObservation
from app.schemas import MovementEventCreate
from app.services.tracking_repository import create_movement_event


@pytest.fixture()
def client() -> Iterator[TestClient]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    app = FastAPI()
    app.include_router(alerts_router, prefix="/api")
    app.include_router(metrics_router, prefix="/api")
    app.state.testing_session = testing_session

    def override_get_db() -> Iterator[Session]:
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)


def seed_movement_event(client: TestClient) -> dict[str, str]:
    testing_session = client.app.state.testing_session
    with testing_session() as db:
        source = VideoSource(name="Alert Source", source_type="synthetic", uri="memory://alert")
        other_source = VideoSource(name="Other Source", source_type="synthetic", uri="memory://other")
        db.add_all([source, other_source])
        db.flush()

        run = DetectionRun(source_id=source.id, detector_name="baseline_cv", status="completed")
        db.add(run)
        db.flush()

        start_frame = VideoFrame(
            source_id=source.id,
            frame_index=1,
            timestamp_seconds=10.0,
            width=100,
            height=100,
        )
        end_frame = VideoFrame(
            source_id=source.id,
            frame_index=2,
            timestamp_seconds=40.0,
            width=100,
            height=100,
        )
        db.add_all([start_frame, end_frame])
        db.flush()

        start_observation = VisualObservation(
            run_id=run.id,
            source_id=source.id,
            frame_id=start_frame.id,
            frame_index=start_frame.frame_index,
            timestamp_seconds=start_frame.timestamp_seconds,
            category="vehicle_like",
            label="alert vehicle",
            confidence=0.76,
            bbox_x=10.0,
            bbox_y=10.0,
            bbox_width=20.0,
            bbox_height=10.0,
            verification_status="verified",
        )
        end_observation = VisualObservation(
            run_id=run.id,
            source_id=source.id,
            frame_id=end_frame.id,
            frame_index=end_frame.frame_index,
            timestamp_seconds=end_frame.timestamp_seconds,
            category="vehicle_like",
            label="alert vehicle",
            confidence=0.81,
            bbox_x=40.0,
            bbox_y=35.0,
            bbox_width=20.0,
            bbox_height=10.0,
            verification_status="needs_review",
        )
        db.add_all([start_observation, end_observation])
        db.flush()

        event = create_movement_event(
            db,
            source.id,
            MovementEventCreate(
                start_observation_id=start_observation.id,
                end_observation_id=end_observation.id,
            ),
            start_observation,
            end_observation,
        )
        return {"source_id": source.id, "other_source_id": other_source.id, "event_id": event.id}


def test_movement_alert_creation_is_evidence_scoped_and_audited(client: TestClient) -> None:
    data = seed_movement_event(client)

    response = client.post(
        f"/api/alerts/movement-events/{data['source_id']}/{data['event_id']}",
        json={"severity": "high", "analyst_name": "Analyst", "note": "Review priority."},
    )

    assert response.status_code == 201
    alert = response.json()["alert"]
    assert alert["source_id"] == data["source_id"]
    assert alert["severity"] == "high"
    assert alert["status"] == "open"
    assert alert["evidence_resource_type"] == "movement_event"
    assert alert["evidence_resource_id"] == data["event_id"]
    assert "human review only" in alert["safety_boundary"]
    for disallowed in ["target", "engage", "strike", "kill", "neutralize"]:
        assert disallowed not in (alert["summary"] + alert["recommended_review_step"]).lower()

    testing_session = client.app.state.testing_session
    with testing_session() as db:
        audit_event = db.scalars(select(AuditEvent)).one()
        details = json.loads(audit_event.details_json)
        assert audit_event.action == "analyst_alert_created"
        assert audit_event.resource_type == "analyst_alert"
        assert details["evidence_resource_id"] == data["event_id"]
        assert details["note"] == "Review priority."


def test_duplicate_movement_alert_reuses_existing_alert(client: TestClient) -> None:
    data = seed_movement_event(client)

    first = client.post(f"/api/alerts/movement-events/{data['source_id']}/{data['event_id']}")
    second = client.post(f"/api/alerts/movement-events/{data['source_id']}/{data['event_id']}")

    assert first.status_code == 201
    assert second.status_code == 201
    assert second.json()["alert"]["id"] == first.json()["alert"]["id"]


def test_alert_listing_filters_by_source_and_status(client: TestClient) -> None:
    data = seed_movement_event(client)
    client.post(f"/api/alerts/movement-events/{data['source_id']}/{data['event_id']}")

    response = client.get("/api/alerts", params={"source_id": data["source_id"], "status": "open"})
    other_response = client.get("/api/alerts", params={"source_id": data["other_source_id"]})

    assert response.status_code == 200
    assert len(response.json()["items"]) == 1
    assert other_response.status_code == 200
    assert other_response.json()["items"] == []


def test_alert_status_update_records_acknowledgement_resolution_and_metrics(
    client: TestClient,
) -> None:
    data = seed_movement_event(client)
    alert_id = client.post(
        f"/api/alerts/movement-events/{data['source_id']}/{data['event_id']}"
    ).json()["alert"]["id"]

    response = client.patch(
        f"/api/alerts/{alert_id}",
        json={"status": "resolved", "analyst_name": "Analyst", "note": "Reviewed."},
    )

    assert response.status_code == 200
    alert = response.json()["alert"]
    assert alert["status"] == "resolved"
    assert alert["acknowledged_by"] == "Analyst"
    assert alert["acknowledged_note"] == "Reviewed."
    assert alert["acknowledged_at"] is not None
    assert alert["resolved_at"] is not None

    metrics_response = client.get("/api/metrics/overview")
    assert metrics_response.status_code == 200
    metrics = metrics_response.json()
    assert metrics["alert_count"] == 1
    assert metrics["open_alert_count"] == 0


def test_movement_alert_rejects_wrong_source_event_pair(client: TestClient) -> None:
    data = seed_movement_event(client)

    response = client.post(
        f"/api/alerts/movement-events/{data['other_source_id']}/{data['event_id']}"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Movement event not found."
