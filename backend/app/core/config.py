from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AI Drone Intelligence Prototype"
    app_env: str = "development"
    database_url: str = "postgresql+psycopg://drone_intel:drone_intel_dev@localhost:5432/drone_intel"
    redis_url: str = "redis://localhost:6379/0"
    backend_cors_origins: str = Field(default="http://localhost:5173")

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.backend_cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

