import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.agent import router as agent_router
from app.api.alerts import router as alerts_router
from app.api.analysis import router as analysis_router
from app.api.audit import router as audit_router
from app.api.detections import router as detections_router
from app.api.health import router as health_router
from app.api.jobs import router as jobs_router
from app.api.maintenance import router as maintenance_router
from app.api.metrics import router as metrics_router
from app.api.operator import router as operator_router
from app.api.reports import router as reports_router
from app.api.runtime import router as runtime_router
from app.api.tracking import router as tracking_router
from app.api.video_sources import router as video_sources_router
from app.core.config import settings
from app.core.logging import configure_logging
from app.db.base import Base
from app.db.session import engine

logger = logging.getLogger("app.requests")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if settings.app_env != "production":
        Base.metadata.create_all(bind=engine)
    yield


def create_app() -> FastAPI:
    configure_logging(settings.log_level)

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Academic prototype backend for simulated drone intelligence workflows.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_logging_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
        request_id = request.headers.get("X-Request-ID") or str(uuid4())
        started_at = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - started_at) * 1000, 2)
            if settings.request_logging_enabled:
                logger.exception(
                    "request_failed",
                    extra={
                        "request_id": request_id,
                        "http": {
                            "method": request.method,
                            "path": request.url.path,
                            "duration_ms": elapsed_ms,
                        },
                        "error": {"type": type(exc).__name__},
                    },
                )
            raise

        response.headers["X-Request-ID"] = request_id
        if settings.request_logging_enabled:
            elapsed_ms = round((time.perf_counter() - started_at) * 1000, 2)
            logger.info(
                "request_completed",
                extra={
                    "request_id": request_id,
                    "http": {
                        "method": request.method,
                        "path": request.url.path,
                        "status_code": response.status_code,
                        "duration_ms": elapsed_ms,
                    },
                },
            )
        return response

    app.include_router(health_router)
    app.include_router(video_sources_router, prefix="/api")
    app.include_router(detections_router, prefix="/api")
    app.include_router(analysis_router, prefix="/api")
    app.include_router(reports_router, prefix="/api")
    app.include_router(tracking_router, prefix="/api")
    app.include_router(alerts_router, prefix="/api")
    app.include_router(agent_router, prefix="/api")
    app.include_router(operator_router, prefix="/api")
    app.include_router(audit_router, prefix="/api")
    app.include_router(metrics_router, prefix="/api")
    app.include_router(jobs_router, prefix="/api")
    app.include_router(runtime_router, prefix="/api")
    app.include_router(maintenance_router, prefix="/api")
    return app


app = create_app()

