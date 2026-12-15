from fastapi.testclient import TestClient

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

