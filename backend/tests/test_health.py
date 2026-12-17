from fastapi.testclient import TestClient

from app import main as app_main
from app.api import health as health_api
from app.main import create_app


def test_health_endpoint_returns_expected_shape() -> None:
    client = TestClient(create_app())

    response = client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["app"]
    assert payload["environment"] == "development"
    assert payload["status"] in {"ok", "degraded"}
    assert payload["database"] in {"ok", "unavailable"}


def test_request_id_header_is_generated() -> None:
    client = TestClient(create_app())

    response = client.get("/health/live")

    assert response.status_code == 200
    assert response.headers["X-Request-ID"]


def test_request_id_header_preserves_caller_value() -> None:
    client = TestClient(create_app())

    request_id = "analyst-session-123"

    response = client.get("/health/live", headers={"X-Request-ID": request_id})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == request_id


def test_liveness_does_not_require_database(monkeypatch) -> None:
    def fail_if_called() -> bool:
        raise AssertionError("liveness should not check database connectivity")

    monkeypatch.setattr(health_api, "check_database", fail_if_called)
    client = TestClient(create_app())

    response = client.get("/health/live")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_readiness_returns_ok_when_database_available(monkeypatch) -> None:
    monkeypatch.setattr(health_api, "check_database", lambda: True)
    client = TestClient(create_app())

    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json()["database"] == "ok"


def test_readiness_returns_unavailable_when_database_unavailable(monkeypatch) -> None:
    monkeypatch.setattr(health_api, "check_database", lambda: False)
    client = TestClient(create_app())

    response = client.get("/health/ready")

    assert response.status_code == 503
    payload = response.json()
    assert payload["status"] == "unavailable"
    assert payload["database"] == "unavailable"


def test_development_startup_creates_schema(monkeypatch) -> None:
    calls: list[dict[str, object]] = []

    monkeypatch.setattr(app_main.settings, "app_env", "development")
    monkeypatch.setattr(
        app_main.Base.metadata,
        "create_all",
        lambda *args, **kwargs: calls.append({"args": args, "kwargs": kwargs}),
    )

    with TestClient(create_app()) as client:
        response = client.get("/health/live")

    assert response.status_code == 200
    assert len(calls) == 1


def test_production_startup_requires_migrations_instead_of_create_all(monkeypatch) -> None:
    calls: list[dict[str, object]] = []

    monkeypatch.setattr(app_main.settings, "app_env", "production")
    monkeypatch.setattr(
        app_main.Base.metadata,
        "create_all",
        lambda *args, **kwargs: calls.append({"args": args, "kwargs": kwargs}),
    )

    with TestClient(create_app()) as client:
        response = client.get("/health/live")

    assert response.status_code == 200
    assert calls == []

