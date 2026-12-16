from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.agent import router as agent_router
from app.api.analysis import router as analysis_router
from app.api.audit import router as audit_router
from app.api.detections import router as detections_router
from app.api.health import router as health_router
from app.api.jobs import router as jobs_router
from app.api.metrics import router as metrics_router
from app.api.operator import router as operator_router
from app.api.reports import router as reports_router
from app.api.video_sources import router as video_sources_router
from app.core.config import settings
from app.db.base import Base
from app.db.session import engine


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    Base.metadata.create_all(bind=engine)
    yield


def create_app() -> FastAPI:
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

    app.include_router(health_router)
    app.include_router(video_sources_router, prefix="/api")
    app.include_router(detections_router, prefix="/api")
    app.include_router(analysis_router, prefix="/api")
    app.include_router(reports_router, prefix="/api")
    app.include_router(agent_router, prefix="/api")
    app.include_router(operator_router, prefix="/api")
    app.include_router(audit_router, prefix="/api")
    app.include_router(metrics_router, prefix="/api")
    app.include_router(jobs_router, prefix="/api")
    return app


app = create_app()

