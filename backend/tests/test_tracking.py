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
    MovementEvent,
    VideoFrame,
    VideoSource,
    VisualObservation,
)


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
