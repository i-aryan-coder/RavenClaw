from concurrent.futures import ThreadPoolExecutor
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
from app.models import ProcessingJob, VideoFrame, VideoSource, utc_now
from app.services import frame_extractor
from app.services.frame_extractor import RtspFrameSample
from app.services.job_repository import create_processing_job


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
    monkeypatch.setattr(settings, "rtsp_reconnect_attempts", 2)
    monkeypatch.setattr(settings, "rtsp_reconnect_delay_seconds", 0)
    monkeypatch.setattr(settings, "rtsp_max_frames_per_run", 2)
    monkeypatch.setattr(frame_extractor, "SessionLocal", testing_session)
    monkeypatch.setattr(frame_extractor.time, "sleep", lambda _: None)

    app = FastAPI()
    app.include_router(video_sources_router, prefix="/api")
    app.state.testing_session = testing_session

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


class FakeRtspCapture:
    def __init__(self) -> None:
        self.closed = False

    def read(self) -> RtspFrameSample:
        return RtspFrameSample(payload=b"jpeg bytes", width=64, height=48)

    def close(self) -> None:
        self.closed = True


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

    latest_response = client.get(f"/api/video-sources/{source_id}/frames/latest")
    assert latest_response.status_code == 200
    image_response = client.get(
        f"/api/video-sources/{source_id}/frames/{latest_response.json()['id']}/image"
    )
    assert image_response.status_code == 200
    assert image_response.headers["content-type"] == "image/jpeg"
    assert image_response.content


def test_create_source_accepts_five_rtsp_sources(client: TestClient) -> None:
    created_ids = []
    for index in range(5):
        response = client.post(
            "/api/video-sources",
            json={
                "name": f"Drone {index}",
                "source_type": "rtsp",
                "uri": f"rtsp://example.test/drone-{index}",
                "frame_sample_rate": 2,
            },
        )

        assert response.status_code == 201
        payload = response.json()
        assert payload["source_type"] == "rtsp"
        assert payload["status"] == "registered"
        assert payload["frame_sample_rate"] == 2
        created_ids.append(payload["id"])

    list_response = client.get("/api/video-sources")

    assert list_response.status_code == 200
    assert {item["id"] for item in list_response.json()["items"]} == set(created_ids)


def test_multi_feed_start_queues_rtsp_sources(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(frame_extractor, "rtsp_capture_factory", lambda _: FakeRtspCapture())
    source_ids = []
    for index in range(3):
        response = client.post(
            "/api/video-sources",
            json={
                "name": f"Workflow Drone {index}",
                "source_type": "rtsp",
                "uri": f"rtsp://example.test/workflow-{index}",
            },
        )
        source_ids.append(response.json()["id"])

    response = client.post("/api/video-sources/multi-feed/start", json={"source_ids": source_ids})

    assert response.status_code == 200
    payload = response.json()
    assert payload["action"] == "start"
    assert payload["requested_count"] == 3
    assert payload["affected_count"] == 3
    assert "human analyst review" in payload["safety_boundary"]
    assert [item["source"]["id"] for item in payload["items"]] == source_ids
    assert all(item["job"]["job_type"] == "frame_extraction" for item in payload["items"])

    list_response = client.get("/api/video-sources")
    completed_sources = [
        item for item in list_response.json()["items"] if item["id"] in set(source_ids)
    ]
    assert {item["status"] for item in completed_sources} == {"completed"}
    assert all(item["extracted_frame_count"] == 2 for item in completed_sources)


def test_multi_feed_start_reports_already_running_sources(client: TestClient) -> None:
    create_response = client.post(
        "/api/video-sources",
        json={"name": "Running", "source_type": "rtsp", "uri": "rtsp://example.test/running"},
    )
    source_id = create_response.json()["id"]
    session_factory = client.app.state.testing_session
    with session_factory() as db:
        source = db.get(VideoSource, source_id)
        assert source is not None
        source.status = "running"
        db.commit()

    response = client.post("/api/video-sources/multi-feed/start", json={"source_ids": [source_id]})

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is False
    assert payload["affected_count"] == 0
    assert payload["items"][0]["message"] == "Source is already running."
    assert payload["items"][0]["job"] is None


def test_multi_feed_stop_marks_running_rtsp_sources_stopped(client: TestClient) -> None:
    source_ids = []
    for index in range(2):
        response = client.post(
            "/api/video-sources",
            json={
                "name": f"Stop Drone {index}",
                "source_type": "rtsp",
                "uri": f"rtsp://example.test/stop-{index}",
            },
        )
        source_ids.append(response.json()["id"])
    session_factory = client.app.state.testing_session
    with session_factory() as db:
        for source_id in source_ids:
            source = db.get(VideoSource, source_id)
            assert source is not None
            source.status = "running"
        db.commit()

    response = client.post("/api/video-sources/multi-feed/stop", json={"source_ids": source_ids})

    assert response.status_code == 200
    payload = response.json()
    assert payload["action"] == "stop"
    assert payload["affected_count"] == 2
    assert [item["source"]["status"] for item in payload["items"]] == ["stopped", "stopped"]
    assert all(item["message"] == "Stop requested." for item in payload["items"])


def test_multi_feed_health_summarizes_stream_sources(client: TestClient) -> None:
    healthy_response = client.post(
        "/api/video-sources",
        json={"name": "Healthy", "source_type": "rtsp", "uri": "rtsp://example.test/healthy"},
    )
    pending_response = client.post(
        "/api/video-sources",
        json={"name": "Pending", "source_type": "rtsp", "uri": "rtsp://example.test/pending"},
    )
    healthy_id = healthy_response.json()["id"]
    pending_id = pending_response.json()["id"]
    session_factory = client.app.state.testing_session
    with session_factory() as db:
        healthy_source = db.get(VideoSource, healthy_id)
        pending_source = db.get(VideoSource, pending_id)
        assert healthy_source is not None
        assert pending_source is not None
        healthy_source.status = "running"
        pending_source.status = "running"
        db.add(
            VideoFrame(
                source_id=healthy_id,
                frame_index=0,
                timestamp_seconds=0,
                storage_uri=None,
                width=1,
                height=1,
                created_at=utc_now(),
            )
        )
        db.commit()

    response = client.get("/api/video-sources/multi-feed/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["source_count"] == 2
    assert payload["running_count"] == 2
    assert payload["healthy_count"] == 1
    assert payload["pending_count"] == 1
    assert "evidence review" in payload["safety_boundary"]


def test_multi_feed_rejects_duplicate_or_unsupported_sources(
    client: TestClient, tmp_path: Path
) -> None:
    video_path = tmp_path / "sample.mp4"
    create_tiny_video(video_path)
    file_response = client.post(
        "/api/video-sources",
        json={"name": "File", "source_type": "file", "uri": str(video_path)},
    )
    file_id = file_response.json()["id"]

    duplicate_response = client.post(
        "/api/video-sources/multi-feed/start", json={"source_ids": [file_id, file_id]}
    )
    unsupported_response = client.post(
        "/api/video-sources/multi-feed/start", json={"source_ids": [file_id]}
    )

    assert duplicate_response.status_code == 400
    assert "unique" in duplicate_response.json()["detail"]
    assert unsupported_response.status_code == 400
    assert "RTSP/WebRTC" in unsupported_response.json()["detail"]


def test_video_source_read_includes_pending_health_contract(client: TestClient) -> None:
    response = client.post(
        "/api/video-sources",
        json={"name": "Pending", "source_type": "rtsp", "uri": "rtsp://example.test/pending"},
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["health_status"] == "pending"
    assert payload["health_diagnostic"] == {
        "state": "missing_evidence",
        "summary": "No latest-frame evidence",
        "detail": "Source is registered, but no latest frame has been stored yet.",
        "operator_next_step": (
            "Start the source to collect latest-frame evidence for analyst review."
        ),
        "action_required": False,
    }
    assert payload["latest_frame_at"] is None
    assert payload["seconds_since_latest_frame"] is None


def test_video_source_health_reflects_latest_frame_recency(client: TestClient) -> None:
    create_response = client.post(
        "/api/video-sources",
        json={"name": "Stale", "source_type": "rtsp", "uri": "rtsp://example.test/stale"},
    )
    source_id = create_response.json()["id"]
    session_factory = client.app.state.testing_session
    with session_factory() as db:
        source = db.get(VideoSource, source_id)
        assert source is not None
        source.status = "running"
        db.add(
            VideoFrame(
                source_id=source_id,
                frame_index=0,
                timestamp_seconds=0,
                storage_uri=None,
                width=1,
                height=1,
                created_at=utc_now().replace(year=2000),
            )
        )
        db.commit()

    stale_response = client.get(f"/api/video-sources/{source_id}")
    assert stale_response.status_code == 200
    assert stale_response.json()["health_status"] == "stale"
    assert stale_response.json()["health_diagnostic"]["state"] == "stale"
    assert stale_response.json()["health_diagnostic"]["summary"] == "Stale latest frame"
    assert "private stream" in stale_response.json()["health_diagnostic"]["operator_next_step"]
    assert stale_response.json()["seconds_since_latest_frame"] > 120


def test_video_source_health_reports_terminal_states(client: TestClient) -> None:
    source_ids: dict[str, str] = {}
    source_statuses = {"Complete": "completed", "Stopped": "stopped", "Broken": "error"}
    for name, status_value in source_statuses.items():
        create_response = client.post(
            "/api/video-sources",
            json={"name": name, "source_type": "rtsp", "uri": f"rtsp://example.test/{name}"},
        )
        source_ids[status_value] = create_response.json()["id"]

    session_factory = client.app.state.testing_session
    with session_factory() as db:
        for status_value, source_id in source_ids.items():
            source = db.get(VideoSource, source_id)
            assert source is not None
            source.status = status_value
            if status_value == "error":
                source.last_error = "capture failed"
            if status_value == "completed":
                db.add(
                    VideoFrame(
                        source_id=source_id,
                        frame_index=0,
                        timestamp_seconds=0,
                        storage_uri=None,
                        width=1,
                        height=1,
                        created_at=utc_now(),
                    )
                )
        db.commit()

    completed_response = client.get(f"/api/video-sources/{source_ids['completed']}")
    stopped_response = client.get(f"/api/video-sources/{source_ids['stopped']}")
    error_response = client.get(f"/api/video-sources/{source_ids['error']}")

    assert completed_response.json()["health_status"] == "healthy"
    assert stopped_response.json()["health_status"] == "offline"
    assert error_response.json()["health_status"] == "error"
    assert error_response.json()["health_diagnostic"]["state"] == "error"
    assert "capture failed" not in error_response.json()["health_diagnostic"]["detail"]
    error_next_step = error_response.json()["health_diagnostic"]["operator_next_step"]
    assert "private runtime source" in error_next_step


def test_rtsp_start_samples_latest_frame_and_updates_status(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    capture = FakeRtspCapture()
    monkeypatch.setattr(frame_extractor, "rtsp_capture_factory", lambda _: capture)
    create_response = client.post(
        "/api/video-sources",
        json={"name": "North", "source_type": "rtsp", "uri": "rtsp://example.test/north"},
    )
    source_id = create_response.json()["id"]

    start_response = client.post(f"/api/video-sources/{source_id}/start")
    source_response = client.get(f"/api/video-sources/{source_id}")
    latest_response = client.get(f"/api/video-sources/{source_id}/frames/latest")

    assert start_response.status_code == 200
    assert source_response.json()["status"] == "completed"
    assert source_response.json()["extracted_frame_count"] == 2
    assert latest_response.status_code == 200
    assert latest_response.json()["frame_index"] == 1
    assert capture.closed is True


def test_rtsp_restart_uses_max_frames_per_run(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    captures = [FakeRtspCapture(), FakeRtspCapture()]
    monkeypatch.setattr(frame_extractor, "rtsp_capture_factory", lambda _: captures.pop(0))
    create_response = client.post(
        "/api/video-sources",
        json={"name": "Restart", "source_type": "rtsp", "uri": "rtsp://example.test/restart"},
    )
    source_id = create_response.json()["id"]

    first_response = client.post(f"/api/video-sources/{source_id}/start")
    second_response = client.post(f"/api/video-sources/{source_id}/start")
    frames_response = client.get(f"/api/video-sources/{source_id}/frames")

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    assert [frame["frame_index"] for frame in frames_response.json()["items"]] == [0, 1, 2, 3]


def test_rtsp_reconnect_limit_sets_explicit_error(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing_capture(_: VideoSource) -> FakeRtspCapture:
        raise OSError("camera unavailable")

    monkeypatch.setattr(frame_extractor, "rtsp_capture_factory", failing_capture)
    create_response = client.post(
        "/api/video-sources",
        json={"name": "East", "source_type": "rtsp", "uri": "rtsp://example.test/east"},
    )
    source_id = create_response.json()["id"]

    response = client.post(f"/api/video-sources/{source_id}/start")
    source_response = client.get(f"/api/video-sources/{source_id}")
    job_id = response.json()["job"]["id"]
    session_factory = client.app.state.testing_session
    with session_factory() as db:
        job = db.get(ProcessingJob, job_id)
        assert job is not None
        assert job.status == "error"
        assert "Unable to open RTSP source" in (job.error or "")

    assert response.status_code == 200
    assert source_response.json()["status"] == "error"
    assert "Unable to open RTSP source" in source_response.json()["last_error"]


def test_stop_endpoint_marks_running_rtsp_source_stopped(client: TestClient) -> None:
    create_response = client.post(
        "/api/video-sources",
        json={"name": "West", "source_type": "rtsp", "uri": "rtsp://example.test/west"},
    )
    source_id = create_response.json()["id"]
    session_factory = client.app.state.testing_session
    with session_factory() as db:
        source = db.get(VideoSource, source_id)
        assert source is not None
        source.status = "running"
        db.commit()

    response = client.post(f"/api/video-sources/{source_id}/stop")

    assert response.status_code == 200
    assert response.json()["source"]["status"] == "stopped"
    assert response.json()["message"] == "Stop requested."


def test_rtsp_retention_prunes_frames_older_than_24h(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    capture = FakeRtspCapture()
    monkeypatch.setattr(frame_extractor, "rtsp_capture_factory", lambda _: capture)
    create_response = client.post(
        "/api/video-sources",
        json={"name": "South", "source_type": "rtsp", "uri": "rtsp://example.test/south"},
    )
    source_id = create_response.json()["id"]
    stale_path = tmp_path / "frames" / source_id / "stale.jpg"
    stale_path.parent.mkdir(parents=True, exist_ok=True)
    stale_path.write_bytes(b"old")
    session_factory = client.app.state.testing_session
    with session_factory() as db:
        db.add(
            VideoFrame(
                source_id=source_id,
                frame_index=-1,
                timestamp_seconds=0,
                storage_uri=str(stale_path),
                width=1,
                height=1,
                created_at=utc_now().replace(year=2000),
            )
        )
        db.commit()

    response = client.post(f"/api/video-sources/{source_id}/start")
    frames_response = client.get(f"/api/video-sources/{source_id}/frames")

    assert response.status_code == 200
    assert stale_path.exists() is False
    assert [frame["frame_index"] for frame in frames_response.json()["items"]] == [0, 1]


def test_multiple_rtsp_sources_can_sample_concurrently_with_fake_capture(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine = create_engine(
        f"sqlite+pysqlite:///{tmp_path / 'rtsp-concurrency.sqlite'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    monkeypatch.setattr(settings, "frame_output_root", str(tmp_path / "frames"))
    monkeypatch.setattr(settings, "rtsp_reconnect_attempts", 2)
    monkeypatch.setattr(settings, "rtsp_reconnect_delay_seconds", 0)
    monkeypatch.setattr(settings, "rtsp_max_frames_per_run", 2)
    monkeypatch.setattr(frame_extractor, "SessionLocal", testing_session)
    monkeypatch.setattr(frame_extractor.time, "sleep", lambda _: None)
    monkeypatch.setattr(frame_extractor, "rtsp_capture_factory", lambda _: FakeRtspCapture())

    source_job_ids = []
    with testing_session() as db:
        for index in range(5):
            source = VideoSource(
                name=f"Concurrent Drone {index}",
                source_type="rtsp",
                uri=f"rtsp://example.test/concurrent-{index}",
                frame_sample_rate=2,
            )
            db.add(source)
            db.commit()
            db.refresh(source)
            job = create_processing_job(
                db,
                job_type="frame_extraction",
                source_id=source.id,
                resource_type="video_source",
                resource_id=source.id,
                metadata={"source_name": source.name},
            )
            source_job_ids.append((source.id, job.id))

    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = [
            executor.submit(frame_extractor.extract_frames_for_source, source_id, job_id)
            for source_id, job_id in source_job_ids
        ]
        for future in futures:
            future.result(timeout=5)

    with testing_session() as db:
        for source_id, job_id in source_job_ids:
            source = db.get(VideoSource, source_id)
            job = db.get(ProcessingJob, job_id)
            assert source is not None
            assert job is not None
            assert source.status == "completed"
            assert source.extracted_frame_count == 2
            assert source.last_error is None
            assert job.status == "completed"
            assert job.progress_current == 2
            assert len(source.frames) == 2
            assert all(Path(frame.storage_uri or "").is_file() for frame in source.frames)

