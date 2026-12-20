import json
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.tracking import router as tracking_router
from app.db.base import Base
from app.db.session import get_db
from app.models import (
    AuditEvent,
    DetectionRun,
    HistoricalRecord,
    MovementEvent,
    VideoFrame,
    VideoSource,
    VisualObservation,
)
from app.services.alert_repository import create_movement_alert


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
    app.include_router(tracking_router, prefix="/api")
    app.state.testing_session = testing_session

    def override_get_db() -> Iterator[Session]:
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)


def seed_observations(client: TestClient) -> dict[str, object]:
    testing_session = client.app.state.testing_session
    with testing_session() as db:
        source = VideoSource(name="Synthetic Review Source", source_type="synthetic", uri="memory://a")
        other_source = VideoSource(name="Other Source", source_type="synthetic", uri="memory://b")
        db.add_all([source, other_source])
        db.flush()

        run = DetectionRun(source_id=source.id, detector_name="baseline_cv", status="completed")
        other_run = DetectionRun(
            source_id=other_source.id, detector_name="baseline_cv", status="completed"
        )
        db.add_all([run, other_run])
        db.flush()

        start_frame = VideoFrame(
            source_id=source.id,
            frame_index=1,
            timestamp_seconds=100.0,
            width=100,
            height=100,
        )
        end_frame = VideoFrame(
            source_id=source.id,
            frame_index=2,
            timestamp_seconds=130.0,
            width=100,
            height=100,
        )
        other_frame = VideoFrame(
            source_id=other_source.id,
            frame_index=1,
            timestamp_seconds=130.0,
            width=100,
            height=100,
        )
        db.add_all([start_frame, end_frame, other_frame])
        db.flush()

        start_observation = VisualObservation(
            run_id=run.id,
            source_id=source.id,
            frame_id=start_frame.id,
            frame_index=start_frame.frame_index,
            timestamp_seconds=start_frame.timestamp_seconds,
            category="vehicle_like",
            label="review vehicle",
            confidence=0.70,
            bbox_x=10.0,
            bbox_y=20.0,
            bbox_width=12.0,
            bbox_height=8.0,
            verification_status="verified",
        )
        end_observation = VisualObservation(
            run_id=run.id,
            source_id=source.id,
            frame_id=end_frame.id,
            frame_index=end_frame.frame_index,
            timestamp_seconds=end_frame.timestamp_seconds,
            category="vehicle_like",
            label="review vehicle",
            confidence=0.72,
            bbox_x=25.0,
            bbox_y=30.0,
            bbox_width=14.0,
            bbox_height=9.0,
            verification_status="needs_review",
        )
        other_observation = VisualObservation(
            run_id=other_run.id,
            source_id=other_source.id,
            frame_id=other_frame.id,
            frame_index=other_frame.frame_index,
            timestamp_seconds=other_frame.timestamp_seconds,
            category="vehicle_like",
            label="review vehicle",
            confidence=0.9,
            bbox_x=60.0,
            bbox_y=60.0,
            bbox_width=12.0,
            bbox_height=8.0,
        )
        db.add_all([start_observation, end_observation, other_observation])
        db.commit()
        return {
            "source_id": source.id,
            "other_source_id": other_source.id,
            "start_observation_id": start_observation.id,
            "end_observation_id": end_observation.id,
            "other_observation_id": other_observation.id,
        }


def create_event(client: TestClient, data: dict[str, object]) -> dict[str, object]:
    response = client.post(
        f"/api/video-sources/{data['source_id']}/tracking/events",
        json={
            "start_observation_id": data["start_observation_id"],
            "end_observation_id": data["end_observation_id"],
        },
    )
    assert response.status_code == 201
    return response.json()["event"]


def test_movement_event_creation_persists_source_observations_and_distance(
    client: TestClient,
) -> None:
    data = seed_observations(client)

    event = create_event(client, data)

    assert isinstance(event["id"], str)
    assert event["source_id"] == data["source_id"]
    assert event["start_observation_id"] == data["start_observation_id"]
    assert event["end_observation_id"] == data["end_observation_id"]
    assert event["start_timestamp_seconds"] == 100.0
    assert event["end_timestamp_seconds"] == 130.0
    assert event["category"] == "vehicle_like"
    assert event["event_type"] == "movement_candidate"
    assert event["pixel_distance"] > 0
    assert event["confidence_delta"] == pytest.approx(0.02)
    assert event["quality_score"] == pytest.approx(0.70)
    assert "human analyst review" in event["quality_note"]
    assert "does not infer hostile intent" in event["quality_note"]
    assert event["bbox_delta"] == {"x": 15.0, "y": 10.0, "width": 2.0, "height": 1.0}
    assert event["verification_status"] == "unverified"


def test_movement_event_rejects_requested_minimum_distance(client: TestClient) -> None:
    data = seed_observations(client)

    response = client.post(
        f"/api/video-sources/{data['source_id']}/tracking/events",
        json={
            "start_observation_id": data["start_observation_id"],
            "end_observation_id": data["end_observation_id"],
            "min_pixel_distance": 25.0,
        },
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Movement candidate is below the requested minimum pixel distance."
    )


def test_duplicate_movement_event_reuses_exact_observation_pair(
    client: TestClient,
) -> None:
    data = seed_observations(client)

    first_event = create_event(client, data)
    second_event = create_event(client, data)

    assert second_event["id"] == first_event["id"]
    testing_session = client.app.state.testing_session
    with testing_session() as db:
        assert len(db.scalars(select(MovementEvent)).all()) == 1


def test_generate_movement_candidates_creates_unverified_temporal_evidence(
    client: TestClient,
) -> None:
    data = seed_observations(client)
    source_id = str(data["source_id"])

    response = client.post(
        f"/api/video-sources/{source_id}/tracking/events/generate",
        json={"lookback_minutes": 30, "min_pixel_distance": 10.0},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["created_count"] == 1
    assert body["reused_count"] == 0
    assert body["skipped_count"] >= 1
    assert "human analyst review" in body["safety_boundary"]
    event = body["items"][0]
    assert event["source_id"] == source_id
    assert event["start_observation_id"] == data["start_observation_id"]
    assert event["end_observation_id"] == data["end_observation_id"]
    assert event["verification_status"] == "unverified"
    assert event["event_type"] == "movement_candidate"
    disallowed_terms = ("target", "engage", "strike", "hostile action")
    combined_text = json.dumps(body).lower()
    assert all(term not in combined_text for term in disallowed_terms)


def test_generate_movement_candidates_reuses_existing_observation_pair(
    client: TestClient,
) -> None:
    data = seed_observations(client)
    source_id = str(data["source_id"])
    first = client.post(
        f"/api/video-sources/{source_id}/tracking/events/generate",
        json={"lookback_minutes": 30, "min_pixel_distance": 10.0},
    )
    assert first.status_code == 200

    second = client.post(
        f"/api/video-sources/{source_id}/tracking/events/generate",
        json={"lookback_minutes": 30, "min_pixel_distance": 10.0},
    )

    assert second.status_code == 200
    body = second.json()
    assert body["created_count"] == 0
    assert body["reused_count"] == 1
    assert body["items"][0]["id"] == first.json()["items"][0]["id"]
    testing_session = client.app.state.testing_session
    with testing_session() as db:
        assert len(db.scalars(select(MovementEvent)).all()) == 1


def test_source_event_listing_respects_limit_status_and_source(client: TestClient) -> None:
    data = seed_observations(client)
    source_id = str(data["source_id"])
    other_source_id = str(data["other_source_id"])
    create_event(client, data)

    response = client.get(
        f"/api/video-sources/{source_id}/tracking/events",
        params={"verification_status": "unverified", "limit": 1},
    )

    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 1
    assert body["items"][0]["source_id"] == source_id

    other_response = client.get(f"/api/video-sources/{other_source_id}/tracking/events")
    assert other_response.status_code == 200
    assert other_response.json()["items"] == []


def test_tracked_object_listing_is_source_scoped(client: TestClient) -> None:
    data = seed_observations(client)
    source_id = str(data["source_id"])
    create_event(client, data)

    response = client.get(f"/api/video-sources/{source_id}/tracking/objects")

    assert response.status_code == 200
    tracked_object = response.json()["items"][0]
    assert tracked_object["source_id"] == source_id
    assert tracked_object["first_observation_id"] == data["start_observation_id"]
    assert tracked_object["latest_observation_id"] == data["end_observation_id"]
    assert tracked_object["observation_count"] == 2
    assert tracked_object["verification_status"] == "unverified"


def test_review_patch_updates_status_and_records_audit(client: TestClient) -> None:
    data = seed_observations(client)
    source_id = str(data["source_id"])
    event_id = create_event(client, data)["id"]

    response = client.patch(
        f"/api/video-sources/{source_id}/tracking/events/{event_id}/review",
        json={
            "verification_status": "verified",
            "analyst_name": "Analyst",
            "note": "Confirmed as temporal evidence for review.",
        },
    )

    assert response.status_code == 200
    event = response.json()["event"]
    assert event["verification_status"] == "verified"
    assert event["reviewed_by"] == "Analyst"
    assert event["review_note"] == "Confirmed as temporal evidence for review."
    assert event["reviewed_at"] is not None

    testing_session = client.app.state.testing_session
    with testing_session() as db:
        audit_event = db.scalars(select(AuditEvent)).one()
        details = json.loads(audit_event.details_json)
        assert audit_event.action == "movement_event_reviewed"
        assert audit_event.resource_type == "movement_event"
        assert audit_event.resource_id == event_id
        assert details == {
            "verification_status": "verified",
            "analyst_name": "Analyst",
            "note": "Confirmed as temporal evidence for review.",
        }


def test_movement_event_evidence_context_returns_structured_review_evidence(
    client: TestClient,
) -> None:
    data = seed_observations(client)
    source_id = str(data["source_id"])
    event_id = create_event(client, data)["id"]

    testing_session = client.app.state.testing_session
    with testing_session() as db:
        event = db.get(MovementEvent, event_id)
        assert event is not None
        assert event.start_observation is not None
        assert event.end_observation is not None
        event.start_observation.evidence_uri = "C:\\private\\maven\\frames\\start.jpg"
        event.end_observation.evidence_uri = "C:\\private\\maven\\frames\\end.jpg"
        matching_record = HistoricalRecord(
            title="Prior reviewed vehicle-like movement",
            description="Synthetic local record for analyst comparison only.",
            category="vehicle_like",
            confidence=0.91,
            verification_status="verified",
            source_reference="rtsp://token-user:secret@camera.local/private-feed",
        )
        unrelated_record = HistoricalRecord(
            title="Prior unrelated person-like movement",
            description="Different explicit category should not match this event.",
            category="person_like",
            confidence=0.99,
            verification_status="verified",
        )
        db.add_all([matching_record, unrelated_record])
        db.flush()
        alert = create_movement_alert(
            db,
            event,
            severity="medium",
            analyst_name="Reviewer",
            note="Review this temporal evidence.",
        )
        alert_id = alert.id
        matching_record_id = matching_record.id

    response = client.get(
        f"/api/video-sources/{source_id}/tracking/events/{event_id}/evidence-context"
    )

    assert response.status_code == 200
    body = response.json()
    assert body["event"]["id"] == event_id
    assert body["start_observation"]["id"] == data["start_observation_id"]
    assert body["end_observation"]["id"] == data["end_observation_id"]
    assert "evidence_uri" not in body["start_observation"]
    assert "evidence_uri" not in body["end_observation"]
    assert [record["id"] for record in body["historical_records"]] == [matching_record_id]
    assert "source_reference" not in body["historical_records"][0]
    assert [alert["id"] for alert in body["linked_alerts"]] == [alert_id]
    assert body["linked_alerts"][0]["evidence_resource_type"] == "movement_event"
    assert body["linked_alerts"][0]["evidence_resource_id"] == event_id
    assert "human analyst review only" in body["safety_boundary"]
    response_text = json.dumps(body)
    for private_value in [
        "C:\\private\\maven\\frames\\start.jpg",
        "C:\\private\\maven\\frames\\end.jpg",
        "rtsp://token-user:secret@camera.local/private-feed",
    ]:
        assert private_value not in response_text
    for disallowed in ["attack", "strike", "kill", "neutralize"]:
        assert disallowed not in body["safety_boundary"].lower()


def test_movement_event_evidence_context_rejects_wrong_source_event_pair(
    client: TestClient,
) -> None:
    data = seed_observations(client)
    event_id = create_event(client, data)["id"]

    response = client.get(
        f"/api/video-sources/{data['other_source_id']}/tracking/events/{event_id}/evidence-context"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Movement event not found."


def test_mismatched_observation_source_returns_404(client: TestClient) -> None:
    data = seed_observations(client)

    response = client.post(
        f"/api/video-sources/{data['source_id']}/tracking/events",
        json={
            "start_observation_id": data["start_observation_id"],
            "end_observation_id": data["other_observation_id"],
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Movement event observations not found for this source."


def test_tracking_response_uses_review_language_without_action_guidance(
    client: TestClient,
) -> None:
    data = seed_observations(client)

    response = client.post(
        f"/api/video-sources/{data['source_id']}/tracking/events",
        json={
            "start_observation_id": data["start_observation_id"],
            "end_observation_id": data["end_observation_id"],
        },
    )

    assert response.status_code == 201
    body = response.json()
    safety_boundary = body["event"]["summary"] + " " + body["message"]
    assert "Movement candidate" in safety_boundary
    assert "temporal evidence" in safety_boundary
    assert "human analyst review" in safety_boundary
    assert "does not infer hostile intent" in safety_boundary
    for disallowed in ["attack", "engage", "strike", "kill", "neutralize"]:
        assert disallowed not in safety_boundary.lower()
