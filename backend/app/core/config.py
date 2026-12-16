from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AI Drone Intelligence Prototype"
    app_env: str = "development"
    database_url: str = "postgresql+psycopg://drone_intel:drone_intel_dev@localhost:5432/drone_intel"
    redis_url: str = "redis://localhost:6379/0"
    backend_cors_origins: str = Field(default="http://localhost:5173")
    data_root: str = "data"
    frame_output_root: str = "data/frames"
    default_frame_sample_rate: float = 1.0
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

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.backend_cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

