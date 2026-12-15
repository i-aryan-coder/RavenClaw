from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import settings
from app.db.health import check_database

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    app: str
    environment: str
    database: str


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    database_status = "ok" if check_database() else "unavailable"
    overall_status = "ok" if database_status == "ok" else "degraded"
    return HealthResponse(
        status=overall_status,
        app=settings.app_name,
        environment=settings.app_env,
        database=database_status,
    )

