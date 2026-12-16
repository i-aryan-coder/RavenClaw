from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.config import settings
from app.db.health import check_database

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    app: str
    environment: str
    database: str


class LiveResponse(BaseModel):
    status: str
    app: str
    environment: str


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


@router.get("/health/live", response_model=LiveResponse)
def live() -> LiveResponse:
    return LiveResponse(status="ok", app=settings.app_name, environment=settings.app_env)


@router.get("/health/ready", response_model=HealthResponse)
def ready() -> HealthResponse | JSONResponse:
    database_status = "ok" if check_database() else "unavailable"
    payload = HealthResponse(
        status="ok" if database_status == "ok" else "unavailable",
        app=settings.app_name,
        environment=settings.app_env,
        database=database_status,
    )
    if payload.status != "ok":
        return JSONResponse(status_code=503, content=payload.model_dump())
    return payload

