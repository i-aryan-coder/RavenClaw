import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_development_allows_unset_api_token() -> None:
    settings = Settings(app_env="development", api_access_token="")

    assert settings.api_access_token is None


def test_production_requires_strong_api_token() -> None:
    with pytest.raises(ValidationError, match="API_ACCESS_TOKEN"):
        Settings(
            app_env="production",
            backend_cors_origins="https://analyst.example.test",
            api_access_token="too-short",
        )


def test_production_rejects_wildcard_cors() -> None:
    with pytest.raises(ValidationError, match="BACKEND_CORS_ORIGINS"):
        Settings(app_env="production", backend_cors_origins="*", api_access_token="x" * 32)


def test_production_accepts_explicit_origins_and_strong_token() -> None:
    settings = Settings(
        app_env="production",
        backend_cors_origins="https://analyst.example.test",
        api_access_token="x" * 32,
    )

    assert settings.cors_origins == ["https://analyst.example.test"]


def test_rejects_invalid_processing_thresholds() -> None:
    with pytest.raises(ValidationError, match="DEFAULT_FRAME_SAMPLE_RATE"):
        Settings(default_frame_sample_rate=0)

    with pytest.raises(ValidationError, match="YOLO_DEFAULT_CONFIDENCE_THRESHOLD"):
        Settings(yolo_default_confidence_threshold=1.5)


def test_local_operator_backend_requires_loopback_url() -> None:
    with pytest.raises(ValidationError, match="OPERATOR_ASSISTANT_LOCAL_MODEL_URL"):
        Settings(
            operator_assistant_backend="ollama",
            operator_assistant_local_model_url="https://remote-model.example.test",
            operator_assistant_local_model_name="local-model",
        )


def test_local_operator_backend_requires_model_name() -> None:
    with pytest.raises(ValidationError, match="OPERATOR_ASSISTANT_LOCAL_MODEL_NAME"):
        Settings(operator_assistant_backend="llama_cpp", operator_assistant_local_model_name="")


def test_local_operator_backend_accepts_loopback_model() -> None:
    settings = Settings(
        operator_assistant_backend="ollama",
        operator_assistant_local_model_url="http://127.0.0.1:11434",
        operator_assistant_local_model_name="local-model",
    )

    assert settings.operator_assistant_backend == "ollama"
