from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AI Drone Intelligence Prototype"
    app_env: Literal["development", "test", "production"] = "development"
    database_url: str = "postgresql+psycopg://drone_intel:drone_intel_dev@localhost:5432/drone_intel"
    redis_url: str = "redis://localhost:6379/0"
    backend_cors_origins: str = Field(default="http://localhost:5173")
    data_root: str = "data"
    frame_output_root: str = "data/frames"
    default_frame_sample_rate: float = 1.0
    rtsp_reconnect_attempts: int = 3
    rtsp_reconnect_delay_seconds: float = 0.5
    rtsp_max_frames_per_run: int = 300
    rtsp_frame_retention_hours: int = 24
    retention_cleanup_interval_seconds: int = 3600
    rtsp_sources_json: str = ""
    yolo_model_path: str | None = None
    yolo_default_confidence_threshold: float = 0.35
    llm_provider: str = "deterministic_mock"
    operator_assistant_backend: Literal["deterministic_mock", "ollama", "llama_cpp"] = (
        "deterministic_mock"
    )
    operator_assistant_local_model_url: str = "http://localhost:11434"
    operator_assistant_local_model_name: str = ""
    operator_assistant_request_timeout_seconds: float = 10.0
    api_access_token: str | None = None
    log_level: str = "INFO"
    request_logging_enabled: bool = True

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    @field_validator("api_access_token", mode="before")
    @classmethod
    def empty_access_token_is_unset(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("log_level", mode="before")
    @classmethod
    def normalize_log_level(cls, value: object) -> str:
        normalized = str(value or "INFO").upper()
        allowed_levels = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}
        if normalized not in allowed_levels:
            raise ValueError(f"LOG_LEVEL must be one of {sorted(allowed_levels)}")
        return normalized

    @field_validator("default_frame_sample_rate")
    @classmethod
    def validate_frame_sample_rate(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("DEFAULT_FRAME_SAMPLE_RATE must be greater than 0")
        return value

    @field_validator("yolo_default_confidence_threshold")
    @classmethod
    def validate_yolo_confidence_threshold(cls, value: float) -> float:
        if value < 0 or value > 1:
            raise ValueError("YOLO_DEFAULT_CONFIDENCE_THRESHOLD must be between 0 and 1")
        return value

    @field_validator("operator_assistant_request_timeout_seconds")
    @classmethod
    def validate_operator_assistant_timeout(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("OPERATOR_ASSISTANT_REQUEST_TIMEOUT_SECONDS must be greater than 0")
        return value

    @field_validator("rtsp_frame_retention_hours", "retention_cleanup_interval_seconds")
    @classmethod
    def validate_positive_retention_setting(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("retention settings must be greater than 0")
        return value

    @model_validator(mode="after")
    def validate_production_settings(self) -> "Settings":
        if not self.cors_origins:
            raise ValueError("BACKEND_CORS_ORIGINS must contain at least one origin")

        if self.operator_assistant_backend in {"ollama", "llama_cpp"}:
            parsed = urlsplit(self.operator_assistant_local_model_url.strip())
            allowed_hosts = {"localhost", "127.0.0.1", "::1"}
            if parsed.scheme != "http" or parsed.hostname not in allowed_hosts:
                raise ValueError(
                    "OPERATOR_ASSISTANT_LOCAL_MODEL_URL must use http://localhost or loopback"
                )
            if not self.operator_assistant_local_model_name.strip():
                raise ValueError(
                    "OPERATOR_ASSISTANT_LOCAL_MODEL_NAME is required for local model backends"
                )

        if self.app_env != "production":
            return self

        if "*" in self.cors_origins:
            raise ValueError("BACKEND_CORS_ORIGINS cannot contain '*' in production")
        if self.api_access_token is None or len(self.api_access_token) < 32:
            raise ValueError("API_ACCESS_TOKEN must be at least 32 characters in production")
        return self

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.backend_cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

