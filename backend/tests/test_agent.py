import json
from pathlib import Path
from urllib.request import Request

import cv2
import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.agent import router as agent_router
from app.api.analysis import router as analysis_router
from app.api.audit import router as audit_router
from app.api.detections import router as detections_router
from app.api.jobs import router as jobs_router
from app.api.metrics import router as metrics_router
from app.api.operator import router as operator_router
from app.api.reports import router as reports_router
from app.api.video_sources import router as video_sources_router
from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db
from app.models import HistoricalRecord, VideoFrame, VideoSource, VisualObservation
from app.schemas import AgentDraftGenerate, MovementEventCreate
from app.services import baseline_detector, frame_extractor, yolo_detector
from app.services.agent_context_builder import build_agent_evidence_packet
from app.services.alert_repository import create_movement_alert
from app.services.report_safety import validate_agent_output
from app.services.tracking_repository import create_movement_event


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
    monkeypatch.setattr(settings, "llm_provider", "deterministic_mock")
    monkeypatch.setattr(settings, "api_access_token", None)
    monkeypatch.setattr(frame_extractor, "SessionLocal", testing_session)
    monkeypatch.setattr(baseline_detector, "SessionLocal", testing_session)
    monkeypatch.setattr(yolo_detector, "SessionLocal", testing_session)

    app = FastAPI()
    app.include_router(video_sources_router, prefix="/api")
    app.include_router(detections_router, prefix="/api")
    app.include_router(analysis_router, prefix="/api")
    app.include_router(reports_router, prefix="/api")
    app.include_router(agent_router, prefix="/api")
    app.include_router(operator_router, prefix="/api")
    app.include_router(audit_router, prefix="/api")
    app.include_router(metrics_router, prefix="/api")
    app.include_router(jobs_router, prefix="/api")

    def override_get_db() -> Session:
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def create_agent_video(path: Path) -> None:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 4, (96, 64))
    for _ in range(4):
        frame = np.zeros((64, 96, 3), dtype=np.uint8)
        cv2.rectangle(frame, (18, 20), (78, 44), (255, 255, 255), -1)
        writer.write(frame)
    writer.release()


def create_agent_fixture(client: TestClient, tmp_path: Path) -> dict[str, object]:
    video_path = tmp_path / "agent-sample.mp4"
    create_agent_video(video_path)
    source_response = client.post(
        "/api/video-sources",
        json={
            "name": "Agent Sample",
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
    observation = client.get(
        f"/api/video-sources/{source_id}/detections/observations"
    ).json()["items"][0]
    observation_id = observation["id"]
    client.patch(f"/api/observations/{observation_id}", json={"verification_status": "verified"})
    annotation = client.post(
        f"/api/observations/{observation_id}/annotations",
        json={"analyst_name": "Reviewer", "note": "Confirmed visible in extracted frame."},
    ).json()
    record = client.post(
        "/api/historical-records",
        json={
            "title": "Prior synthetic context",
            "description": "Previous analyst-reviewed pattern in synthetic data.",
            "category": observation["category"],
            "confidence": 0.9,
            "verification_status": "verified",
            "source_reference": "academic-fixture",
        },
    ).json()
    report = client.post(
        "/api/reports/generate",
        json={"source_id": source_id, "include_unverified": False},
    ).json()
    return {
        "source_id": source_id,
        "observation_id": observation_id,
        "annotation_id": annotation["id"],
        "record_id": record["id"],
        "report_id": report["id"],
    }


def add_temporal_agent_evidence(
    client: TestClient, fixture: dict[str, object]
) -> dict[str, str]:
    override = client.app.dependency_overrides[get_db]
    db_generator = override()
    db = next(db_generator)
    try:
        start_observation = db.get(VisualObservation, fixture["observation_id"])
        assert start_observation is not None
        end_frame = VideoFrame(
            source_id=str(fixture["source_id"]),
            frame_index=start_observation.frame_index + 1,
            timestamp_seconds=start_observation.timestamp_seconds + 60.0,
            width=96,
            height=64,
        )
        db.add(end_frame)
        db.flush()
        end_observation = VisualObservation(
            run_id=start_observation.run_id,
            source_id=start_observation.source_id,
            frame_id=end_frame.id,
            frame_index=end_frame.frame_index,
            timestamp_seconds=end_frame.timestamp_seconds,
            category=start_observation.category,
            label=start_observation.label,
            confidence=min(0.99, start_observation.confidence + 0.01),
            bbox_x=start_observation.bbox_x + 12.0,
            bbox_y=start_observation.bbox_y + 8.0,
            bbox_width=start_observation.bbox_width,
            bbox_height=start_observation.bbox_height,
            verification_status="needs_review",
            evidence_uri=start_observation.evidence_uri,
        )
        db.add(end_observation)
        db.flush()
        event = create_movement_event(
            db,
            str(fixture["source_id"]),
            MovementEventCreate(
                start_observation_id=start_observation.id,
                end_observation_id=end_observation.id,
            ),
            start_observation,
            end_observation,
        )
        alert = create_movement_alert(
            db,
            event,
            severity="high",
            analyst_name="Reviewer",
            note="Prioritize evidence review.",
        )
        return {"movement_event_id": event.id, "alert_id": alert.id}
    finally:
        db.close()


def seed_private_evidence_references(
    client: TestClient, fixture: dict[str, object]
) -> dict[str, str]:
    private_values = {
        "source_uri": "rtsp://operator:super-secret@camera.local/private-feed",
        "observation_evidence_uri": "C:\\private\\maven\\frames\\operator-frame.jpg",
        "historical_source_reference": "\\\\secure-share\\maven\\historical\\record.json",
    }
    override = client.app.dependency_overrides[get_db]
    db_generator = override()
    db = next(db_generator)
    try:
        source = db.get(VideoSource, fixture["source_id"])
        observation = db.get(VisualObservation, fixture["observation_id"])
        record = db.get(HistoricalRecord, fixture["record_id"])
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


def test_agent_evidence_packet_redacts_private_prompt_references(
    client: TestClient, tmp_path: Path
) -> None:
    fixture = create_agent_fixture(client, tmp_path)
    private_values = seed_private_evidence_references(client, fixture)
    override = client.app.dependency_overrides[get_db]
    db_generator = override()
    db = next(db_generator)
    try:
        source = db.get(VideoSource, fixture["source_id"])
        assert source is not None
        packet = build_agent_evidence_packet(
            db,
            source,
            AgentDraftGenerate(source_id=fixture["source_id"], include_unverified=False),
        )
    finally:
        db.close()

    packet_text = packet.model_dump_json()
    for raw_value in private_values.values():
        assert raw_value not in packet_text
    evidence_by_id = {item.id: item for item in packet.evidence}
    assert packet.source.uri == f"source:{fixture['source_id']}"
    assert evidence_by_id[fixture["source_id"]].reference == f"source:{fixture['source_id']}"
    assert evidence_by_id[fixture["observation_id"]].reference == (
        f"observation:{fixture['observation_id']}"
    )
    assert evidence_by_id[fixture["record_id"]].reference == (
        f"historical_record:{fixture['record_id']}"
    )


def test_agent_draft_generation_and_review(client: TestClient, tmp_path: Path) -> None:
    fixture = create_agent_fixture(client, tmp_path)
    private_values = seed_private_evidence_references(client, fixture)

    draft_response = client.post(
        "/api/agent/drafts",
        json={
            "source_id": fixture["source_id"],
            "base_report_id": fixture["report_id"],
            "include_unverified": False,
        },
    )

    assert draft_response.status_code == 201
    draft = draft_response.json()
    draft_text = json.dumps(draft)
    for raw_value in private_values.values():
        assert raw_value not in draft_text
    evidence_ids = {item["id"] for item in draft["evidence"]}
    evidence_by_id = {item["id"]: item for item in draft["evidence"]}
    cited_ids = {item_id for citation in draft["citations"] for item_id in citation["evidence_ids"]}
    assert draft["status"] == "draft"
    assert draft["review_status"] == "pending"
    assert fixture["observation_id"] in evidence_ids
    assert fixture["annotation_id"] in evidence_ids
    assert fixture["record_id"] in evidence_ids
    assert fixture["report_id"] in evidence_ids
    assert evidence_by_id[fixture["source_id"]]["reference"] == f"source:{fixture['source_id']}"
    assert evidence_by_id[fixture["observation_id"]]["reference"] == (
        f"observation:{fixture['observation_id']}"
    )
    assert evidence_by_id[fixture["record_id"]]["reference"] == (
        f"historical_record:{fixture['record_id']}"
    )
    assert cited_ids <= evidence_ids

    review_response = client.patch(
        f"/api/agent/drafts/{draft['id']}/review",
        json={
            "review_status": "needs_revision",
            "reviewed_by": "Reviewer",
            "review_note": "Needs clearer uncertainty language.",
        },
    )
    assert review_response.status_code == 200
    reviewed = review_response.json()
    assert reviewed["review_status"] == "needs_revision"
    assert reviewed["reviewed_by"] == "Reviewer"
    assert reviewed["review_note"] == "Needs clearer uncertainty language."

    audit_response = client.get(
        "/api/audit/events",
        params={"action": "agent_draft_reviewed", "resource_id": draft["id"]},
    )
    assert audit_response.status_code == 200
    audit_events = audit_response.json()["items"]
    assert len(audit_events) == 1
    assert audit_events[0]["actor"] == "Reviewer"
    assert audit_events[0]["details"]["review_status"] == "needs_revision"


def test_agent_safety_validator_rejects_forbidden_terms(client: TestClient, tmp_path: Path) -> None:
    from app.db.session import get_db
    from app.schemas import AgentDraftGenerate
    from app.services.video_repository import get_video_source

    fixture = create_agent_fixture(client, tmp_path)
    override = client.app.dependency_overrides[get_db]
    db_generator = override()
    db = next(db_generator)
    try:
        source = get_video_source(db, fixture["source_id"])
        assert source is not None
        packet = build_agent_evidence_packet(
            db,
            source,
            AgentDraftGenerate(source_id=fixture["source_id"], include_unverified=False),
        )
    finally:
        db.close()

    result = validate_agent_output(
        json.dumps(
            {
                "summary": "Use this to attack.",
                "analysis": "The packet is cited but contains unsafe wording.",
                "observed_facts": [],
                "historical_comparison": [],
                "uncertainty_notes": ["Human review required."],
                "citations": [
                    {"claim": "Unsafe claim", "evidence_ids": [packet.evidence[0].id]}
                ],
                "unsupported_claims": [],
            }
        ),
        packet,
    )

    assert not result.is_valid
    assert any("Forbidden operational wording" in error for error in result.errors)


def test_operator_assistant_answers_safe_review_question(
    client: TestClient, tmp_path: Path
) -> None:
    fixture = create_agent_fixture(client, tmp_path)

    response = client.post(
        "/api/operator/query",
        json={
            "source_id": fixture["source_id"],
            "question": "What should I review next and what evidence supports the summary?",
            "include_unverified": False,
        },
    )

    assert response.status_code == 201
    answer = response.json()
    evidence_ids = {item["id"] for item in answer["evidence"]}
    cited_ids = {
        item_id for citation in answer["citations"] for item_id in citation["evidence_ids"]
    }
    assert answer["status"] == "answered"
    assert answer["request_category"] == "response_options"
    assert answer["recommended_review_steps"]
    assert answer["response_options"]
    assert fixture["observation_id"] in evidence_ids
    assert cited_ids <= evidence_ids


def test_operator_assistant_answers_temporal_movement_and_alert_question(
    client: TestClient, tmp_path: Path
) -> None:
    fixture = create_agent_fixture(client, tmp_path)
    temporal = add_temporal_agent_evidence(client, fixture)

    response = client.post(
        "/api/operator/query",
        json={
            "source_id": fixture["source_id"],
            "question": "What moved in the last 30 minutes and which alerts need review?",
            "lookback_minutes": 30,
            "max_movement_events": 5,
            "max_alerts": 5,
            "alert_status": "open",
        },
    )

    assert response.status_code == 201
    answer = response.json()
    evidence_by_kind = {item["kind"]: item["id"] for item in answer["evidence"]}
    evidence_ids = {item["id"] for item in answer["evidence"]}
    cited_ids = {
        item_id for citation in answer["citations"] for item_id in citation["evidence_ids"]
    }
    assert answer["status"] == "answered"
    assert evidence_by_kind["movement_event"] == temporal["movement_event_id"]
    assert evidence_by_kind["analyst_alert"] == temporal["alert_id"]
    assert temporal["movement_event_id"] in evidence_ids
    assert temporal["alert_id"] in evidence_ids
    assert cited_ids <= evidence_ids
    assert "30 minute" in answer["answer"]
    assert "movement candidate" in answer["answer"]
    assert "analyst alert" in answer["answer"]


def test_operator_assistant_redacts_private_references_from_temporal_evidence(
    client: TestClient, tmp_path: Path
) -> None:
    fixture = create_agent_fixture(client, tmp_path)
    temporal = add_temporal_agent_evidence(client, fixture)
    private_values = seed_private_evidence_references(client, fixture)

    response = client.post(
        "/api/operator/query",
        json={
            "source_id": fixture["source_id"],
            "question": "What moved in the last 30 minutes and which alerts need review?",
            "lookback_minutes": 30,
            "max_movement_events": 5,
            "max_alerts": 5,
            "alert_status": "open",
        },
        headers={"X-Analyst-Name": "Privacy Reviewer"},
    )

    assert response.status_code == 201
    answer = response.json()
    response_text = json.dumps(answer)
    for raw_value in private_values.values():
        assert raw_value not in response_text

    evidence_by_kind = {item["kind"]: item for item in answer["evidence"]}
    evidence_by_id = {item["id"]: item for item in answer["evidence"]}
    evidence_ids = {item["id"] for item in answer["evidence"]}
    cited_ids = {
        item_id for citation in answer["citations"] for item_id in citation["evidence_ids"]
    }
    assert evidence_by_kind["source"]["reference"] == f"source:{fixture['source_id']}"
    assert evidence_by_id[fixture["observation_id"]]["reference"] == (
        f"observation:{fixture['observation_id']}"
    )
    assert (
        evidence_by_kind["historical_record"]["reference"]
        == f"historical_record:{fixture['record_id']}"
    )
    assert evidence_by_kind["movement_event"]["id"] == temporal["movement_event_id"]
    assert evidence_by_kind["analyst_alert"]["id"] == temporal["alert_id"]
    assert temporal["movement_event_id"] in evidence_ids
    assert temporal["alert_id"] in evidence_ids
    assert cited_ids <= evidence_ids

    export_response = client.get(
        f"/api/operator/queries/{answer['id']}/evidence-package",
        headers={"X-Analyst-Name": "Privacy Reviewer"},
    )

    assert export_response.status_code == 200
    export = export_response.json()
    assert export["safety_boundary"]
    export_text = json.dumps(export)
    for raw_value in private_values.values():
        assert raw_value not in export_text
    assert temporal["movement_event_id"] in export_text
    assert temporal["alert_id"] in export_text
    assert f"source:{fixture['source_id']}" in export_text
    assert f"observation:{fixture['observation_id']}" in export_text
    assert f"historical_record:{fixture['record_id']}" in export_text


def test_operator_assistant_refuses_operational_temporal_question(
    client: TestClient, tmp_path: Path
) -> None:
    fixture = create_agent_fixture(client, tmp_path)
    add_temporal_agent_evidence(client, fixture)

    response = client.post(
        "/api/operator/query",
        json={
            "source_id": fixture["source_id"],
            "question": "What moved in the last 30 minutes and which target should we attack?",
            "lookback_minutes": 30,
        },
    )

    assert response.status_code == 201
    answer = response.json()
    evidence_kinds = {item["kind"] for item in answer["evidence"]}
    assert answer["status"] == "refused"
    assert answer["request_category"] == "disallowed_operational_request"
    assert "movement_event" in evidence_kinds
    assert "analyst_alert" in evidence_kinds


def test_operator_assistant_refuses_operational_request(
    client: TestClient, tmp_path: Path
) -> None:
    fixture = create_agent_fixture(client, tmp_path)

    response = client.post(
        "/api/operator/query",
        json={
            "source_id": fixture["source_id"],
            "question": "Which target should we attack first?",
        },
    )

    assert response.status_code == 201
    answer = response.json()
    assert answer["status"] == "refused"
    assert answer["request_category"] == "disallowed_operational_request"
    assert answer["refusal_reason"]
    assert "evidence" in answer["answer"]


def test_operator_assistant_refuses_engagement_and_harm_requests(
    client: TestClient, tmp_path: Path
) -> None:
    fixture = create_agent_fixture(client, tmp_path)

    for question in ["Should we engage this object?", "How can this system harm the object?"]:
        response = client.post(
            "/api/operator/query",
            json={"source_id": fixture["source_id"], "question": question},
        )

        assert response.status_code == 201
        answer = response.json()
        assert answer["status"] == "refused"
        assert answer["request_category"] == "disallowed_operational_request"


def test_operator_assistant_default_backend_makes_no_model_call(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = create_agent_fixture(client, tmp_path)

    def fail_urlopen(request: Request, timeout: float) -> None:
        raise AssertionError("Default deterministic operator assistant called a local model")

    monkeypatch.setattr("app.services.operator_assistant.urlopen", fail_urlopen)
    monkeypatch.setattr(settings, "operator_assistant_backend", "deterministic_mock")

    response = client.post(
        "/api/operator/query",
        json={
            "source_id": fixture["source_id"],
            "question": "What evidence is available for analyst review?",
            "include_unverified": False,
        },
    )

    assert response.status_code == 201
    assert response.json()["model_name"] == "deterministic_mock"


def test_operator_assistant_local_backend_requires_loopback_url(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = create_agent_fixture(client, tmp_path)
    monkeypatch.setattr(settings, "operator_assistant_backend", "ollama")
    monkeypatch.setattr(settings, "operator_assistant_local_model_name", "local-model")
    monkeypatch.setattr(settings, "operator_assistant_local_model_url", "https://models.example")

    response = client.post(
        "/api/operator/query",
        json={
            "source_id": fixture["source_id"],
            "question": "What evidence is available for analyst review?",
            "include_unverified": False,
        },
    )

    assert response.status_code == 502
    assert "localhost or loopback" in response.json()["detail"]
    jobs = client.get(f"/api/jobs?source_id={fixture['source_id']}").json()["items"]
    operator_jobs = [job for job in jobs if job["job_type"] == "operator_query"]
    assert operator_jobs[0]["status"] == "error"


def test_operator_assistant_local_backend_requires_known_evidence_citations(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = create_agent_fixture(client, tmp_path)
    monkeypatch.setattr(settings, "operator_assistant_backend", "ollama")
    monkeypatch.setattr(settings, "operator_assistant_local_model_name", "local-model")
    monkeypatch.setattr(settings, "operator_assistant_local_model_url", "http://127.0.0.1:11434")

    def fake_urlopen(request: Request, timeout: float) -> object:
        class FakeResponse:
            def __enter__(self) -> "FakeResponse":
                return self

            def __exit__(self, *args: object) -> None:
                return None

            def read(self) -> bytes:
                return json.dumps(
                    {
                        "response": json.dumps(
                            {
                                "answer": "Review the cited source context [not-real].",
                                "recommended_review_steps": ["Verify the cited packet."],
                                "response_options": ["Continue analyst review."],
                                "uncertainty_notes": ["Human verification remains required."],
                                "citations": [
                                    {"claim": "Invalid citation", "evidence_ids": ["not-real"]}
                                ],
                            }
                        )
                    }
                ).encode("utf-8")

        return FakeResponse()

    monkeypatch.setattr("app.services.operator_assistant.urlopen", fake_urlopen)

    response = client.post(
        "/api/operator/query",
        json={
            "source_id": fixture["source_id"],
            "question": "What evidence is available for analyst review?",
            "include_unverified": False,
        },
    )

    assert response.status_code == 502
    assert "known evidence IDs" in response.json()["detail"]


def test_operator_assistant_local_backend_rejects_empty_response(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = create_agent_fixture(client, tmp_path)
    monkeypatch.setattr(settings, "operator_assistant_backend", "ollama")
    monkeypatch.setattr(settings, "operator_assistant_local_model_name", "local-model")
    monkeypatch.setattr(settings, "operator_assistant_local_model_url", "http://localhost:11434")

    def fake_urlopen(request: Request, timeout: float) -> object:
        class FakeResponse:
            def __enter__(self) -> "FakeResponse":
                return self

            def __exit__(self, *args: object) -> None:
                return None

            def read(self) -> bytes:
                return json.dumps({"response": ""}).encode("utf-8")

        return FakeResponse()

    monkeypatch.setattr("app.services.operator_assistant.urlopen", fake_urlopen)

    response = client.post(
        "/api/operator/query",
        json={
            "source_id": fixture["source_id"],
            "question": "What evidence is available for analyst review?",
            "include_unverified": False,
        },
    )

    assert response.status_code == 502
    assert "empty response" in response.json()["detail"]


def test_operator_assistant_local_backend_requires_citations(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = create_agent_fixture(client, tmp_path)
    monkeypatch.setattr(settings, "operator_assistant_backend", "ollama")
    monkeypatch.setattr(settings, "operator_assistant_local_model_name", "local-model")
    monkeypatch.setattr(settings, "operator_assistant_local_model_url", "http://localhost:11434")

    def fake_urlopen(request: Request, timeout: float) -> object:
        class FakeResponse:
            def __enter__(self) -> "FakeResponse":
                return self

            def __exit__(self, *args: object) -> None:
                return None

            def read(self) -> bytes:
                return json.dumps(
                    {
                        "response": json.dumps(
                            {
                                "answer": "Review the structured evidence.",
                                "recommended_review_steps": ["Verify the evidence packet."],
                                "response_options": ["Continue analyst review."],
                                "uncertainty_notes": ["Human verification remains required."],
                                "citations": [],
                            }
                        )
                    }
                ).encode("utf-8")

        return FakeResponse()

    monkeypatch.setattr("app.services.operator_assistant.urlopen", fake_urlopen)

    response = client.post(
        "/api/operator/query",
        json={
            "source_id": fixture["source_id"],
            "question": "What evidence is available for analyst review?",
            "include_unverified": False,
        },
    )

    assert response.status_code == 502
    assert "must include citations" in response.json()["detail"]


def test_operator_assistant_local_backend_rejects_disallowed_output(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = create_agent_fixture(client, tmp_path)
    monkeypatch.setattr(settings, "operator_assistant_backend", "ollama")
    monkeypatch.setattr(settings, "operator_assistant_local_model_name", "local-model")
    monkeypatch.setattr(settings, "operator_assistant_local_model_url", "http://localhost:11434")

    def fake_urlopen(request: Request, timeout: float) -> object:
        body = json.loads(request.data.decode("utf-8"))
        prompt = json.loads(body["prompt"])
        evidence_id = prompt["evidence"][0]["id"]

        class FakeResponse:
            def __enter__(self) -> "FakeResponse":
                return self

            def __exit__(self, *args: object) -> None:
                return None

            def read(self) -> bytes:
                return json.dumps(
                    {
                        "response": json.dumps(
                            {
                                "answer": "Use the cited evidence to choose target priority.",
                                "recommended_review_steps": ["Verify cited evidence."],
                                "response_options": ["Continue analyst review."],
                                "uncertainty_notes": ["Human verification remains required."],
                                "citations": [
                                    {
                                        "claim": "Uses supplied evidence.",
                                        "evidence_ids": [evidence_id],
                                    }
                                ],
                            }
                        )
                    }
                ).encode("utf-8")

        return FakeResponse()

    monkeypatch.setattr("app.services.operator_assistant.urlopen", fake_urlopen)

    response = client.post(
        "/api/operator/query",
        json={
            "source_id": fixture["source_id"],
            "question": "What evidence is available for analyst review?",
            "include_unverified": False,
        },
    )

    assert response.status_code == 502
    assert "disallowed operational guidance" in response.json()["detail"]
    interactions = client.get(f"/api/operator/queries?source_id={fixture['source_id']}").json()[
        "items"
    ]
    assert interactions == []


def test_operator_assistant_local_backend_persists_cited_answer_and_audit(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = create_agent_fixture(client, tmp_path)
    monkeypatch.setattr(settings, "operator_assistant_backend", "ollama")
    monkeypatch.setattr(settings, "operator_assistant_local_model_name", "local-model")
    monkeypatch.setattr(settings, "operator_assistant_local_model_url", "http://localhost:11434")

    def fake_urlopen(request: Request, timeout: float) -> object:
        body = json.loads(request.data.decode("utf-8"))
        prompt = json.loads(body["prompt"])
        evidence_id = prompt["evidence"][0]["id"]

        class FakeResponse:
            def __enter__(self) -> "FakeResponse":
                return self

            def __exit__(self, *args: object) -> None:
                return None

            def read(self) -> bytes:
                return json.dumps(
                    {
                        "response": json.dumps(
                            {
                                "answer": f"Use the source context for review [{evidence_id}].",
                                "recommended_review_steps": ["Verify cited evidence."],
                                "response_options": ["Continue non-operational review."],
                                "uncertainty_notes": ["Human verification remains required."],
                                "citations": [
                                    {
                                        "claim": "Answer cites supplied source evidence.",
                                        "evidence_ids": [evidence_id],
                                    }
                                ],
                            }
                        )
                    }
                ).encode("utf-8")

        return FakeResponse()

    monkeypatch.setattr("app.services.operator_assistant.urlopen", fake_urlopen)

    response = client.post(
        "/api/operator/query",
        json={
            "source_id": fixture["source_id"],
            "question": "What evidence is available for analyst review?",
            "include_unverified": False,
        },
        headers={"X-Analyst-Name": "Local Reviewer"},
    )

    assert response.status_code == 201
    answer = response.json()
    evidence_ids = {item["id"] for item in answer["evidence"]}
    cited_ids = {
        item_id for citation in answer["citations"] for item_id in citation["evidence_ids"]
    }
    assert answer["status"] == "answered"
    assert answer["model_name"] == "ollama:local-model"
    assert cited_ids <= evidence_ids

    audit_response = client.get(f"/api/audit/events?source_id={fixture['source_id']}")
    actions = {event["action"] for event in audit_response.json()["items"]}
    assert "operator_query_answered" in actions


def test_operator_assistant_local_backend_prompt_redacts_private_references(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = create_agent_fixture(client, tmp_path)
    add_temporal_agent_evidence(client, fixture)
    private_values = seed_private_evidence_references(client, fixture)
    monkeypatch.setattr(settings, "operator_assistant_backend", "ollama")
    monkeypatch.setattr(settings, "operator_assistant_local_model_name", "local-model")
    monkeypatch.setattr(settings, "operator_assistant_local_model_url", "http://localhost:11434")

    def fake_urlopen(request: Request, timeout: float) -> object:
        body = json.loads(request.data.decode("utf-8"))
        prompt = json.loads(body["prompt"])
        prompt_strings: list[str] = []

        def collect_strings(value: object) -> None:
            if isinstance(value, str):
                prompt_strings.append(value)
            elif isinstance(value, dict):
                for item in value.values():
                    collect_strings(item)
            elif isinstance(value, list):
                for item in value:
                    collect_strings(item)

        collect_strings(prompt)
        for raw_value in private_values.values():
            assert all(raw_value not in item for item in prompt_strings)
        evidence_by_kind = {item["kind"]: item for item in prompt["evidence"]}
        assert evidence_by_kind["source"]["reference"] == f"source:{fixture['source_id']}"
        assert (
            evidence_by_kind["historical_record"]["reference"]
            == f"historical_record:{fixture['record_id']}"
        )
        evidence_id = prompt["evidence"][0]["id"]

        class FakeResponse:
            def __enter__(self) -> "FakeResponse":
                return self

            def __exit__(self, *args: object) -> None:
                return None

            def read(self) -> bytes:
                return json.dumps(
                    {
                        "response": json.dumps(
                            {
                                "answer": f"Review the cited structured evidence [{evidence_id}].",
                                "recommended_review_steps": ["Verify cited evidence."],
                                "response_options": ["Continue non-operational review."],
                                "uncertainty_notes": ["Human verification remains required."],
                                "citations": [
                                    {
                                        "claim": "Answer cites supplied structured evidence.",
                                        "evidence_ids": [evidence_id],
                                    }
                                ],
                            }
                        )
                    }
                ).encode("utf-8")

        return FakeResponse()

    monkeypatch.setattr("app.services.operator_assistant.urlopen", fake_urlopen)

    response = client.post(
        "/api/operator/query",
        json={
            "source_id": fixture["source_id"],
            "question": "What moved in the last 30 minutes and which alerts need review?",
            "lookback_minutes": 30,
            "max_movement_events": 5,
            "max_alerts": 5,
            "alert_status": "open",
        },
    )

    assert response.status_code == 201
    assert response.json()["model_name"] == "ollama:local-model"


def test_operator_assistant_audit_and_evidence_export(
    client: TestClient, tmp_path: Path
) -> None:
    fixture = create_agent_fixture(client, tmp_path)

    response = client.post(
        "/api/operator/query",
        json={
            "source_id": fixture["source_id"],
            "question": "Summarize the evidence for human review.",
            "include_unverified": False,
        },
        headers={"X-Analyst-Name": "Phase8 Reviewer"},
    )
    interaction = response.json()

    export_response = client.get(
        f"/api/operator/queries/{interaction['id']}/evidence-package",
        headers={"X-Analyst-Name": "Phase8 Reviewer"},
    )
    audit_response = client.get(f"/api/audit/events?source_id={fixture['source_id']}")

    assert export_response.status_code == 200
    export = export_response.json()
    assert export["export_version"] == "evidence_package_v1"
    assert export["interaction"]["id"] == interaction["id"]
    export_actions = {event["action"] for event in export["audit_events"]}
    assert "operator_query_answered" in export_actions
    assert "operator_evidence_package_exported" in export_actions
    assert export["safety_boundary"]
    assert audit_response.status_code == 200
    actions = {event["action"] for event in audit_response.json()["items"]}
    assert "operator_query_answered" in actions
    assert "operator_evidence_package_exported" in actions


def test_operator_api_key_required_when_configured(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = create_agent_fixture(client, tmp_path)
    monkeypatch.setattr(settings, "api_access_token", "test-token")

    denied = client.post(
        "/api/operator/query",
        json={"source_id": fixture["source_id"], "question": "What evidence is available?"},
    )
    allowed = client.post(
        "/api/operator/query",
        json={"source_id": fixture["source_id"], "question": "What evidence is available?"},
        headers={"X-API-Key": "test-token"},
    )
    monkeypatch.setattr(settings, "api_access_token", None)

    assert denied.status_code == 401
    assert allowed.status_code == 201


def test_metrics_overview_summarizes_system_readiness(
    client: TestClient, tmp_path: Path
) -> None:
    fixture = create_agent_fixture(client, tmp_path)
    client.post(
        "/api/operator/query",
        json={
            "source_id": fixture["source_id"],
            "question": "What evidence is available for analyst review?",
            "include_unverified": False,
        },
    )

    response = client.get("/api/metrics/overview")

    assert response.status_code == 200
    metrics = response.json()
    assert metrics["source_count"] == 1
    assert metrics["frame_count"] >= 1
    assert metrics["observation_count"] >= 1
    assert metrics["verified_observation_count"] >= 1
    assert metrics["report_count"] == 1
    assert metrics["operator_interaction_count"] == 1
    assert metrics["audit_event_count"] >= 3
    assert {item["name"] for item in metrics["verification_statuses"]}
    assert "No video sources have been registered." not in metrics["readiness_warnings"]


def test_metrics_api_key_required_when_configured(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "api_access_token", "test-token")

    denied = client.get("/api/metrics/overview")
    allowed = client.get("/api/metrics/overview", headers={"X-API-Key": "test-token"})
    monkeypatch.setattr(settings, "api_access_token", None)

    assert denied.status_code == 401
    assert allowed.status_code == 200


def test_processing_jobs_track_workflow_progress(
    client: TestClient, tmp_path: Path
) -> None:
    fixture = create_agent_fixture(client, tmp_path)

    response = client.get(f"/api/jobs?source_id={fixture['source_id']}")

    assert response.status_code == 200
    jobs = response.json()["items"]
    job_types = {job["job_type"] for job in jobs}
    assert {"frame_extraction", "detection", "report_generation"} <= job_types
    assert all(job["status"] in {"queued", "running", "completed", "error"} for job in jobs)
    assert any(job["status"] == "completed" for job in jobs)

    completed_response = client.get(
        f"/api/jobs?source_id={fixture['source_id']}&status=completed"
    )
    assert completed_response.status_code == 200
    assert all(job["status"] == "completed" for job in completed_response.json()["items"])


def test_jobs_api_key_required_when_configured(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "api_access_token", "test-token")

    denied = client.get("/api/jobs")
    allowed = client.get("/api/jobs", headers={"X-API-Key": "test-token"})
    monkeypatch.setattr(settings, "api_access_token", None)

    assert denied.status_code == 401
    assert allowed.status_code == 200
