from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import require_api_key
from app.db.session import get_db
from app.schemas import RtspRuntimeImportResponse, RtspRuntimePreviewResponse
from app.services.rtsp_runtime_config import (
    RtspRuntimeImportError,
    build_rtsp_runtime_preview,
    import_rtsp_runtime_sources,
)

router = APIRouter(prefix="/runtime", tags=["runtime"], dependencies=[Depends(require_api_key)])
DbSession = Annotated[Session, Depends(get_db)]


@router.get("/rtsp-sources/preview", response_model=RtspRuntimePreviewResponse)
def preview_rtsp_sources() -> RtspRuntimePreviewResponse:
    return build_rtsp_runtime_preview(settings.rtsp_sources_json)


@router.post("/rtsp-sources/import", response_model=RtspRuntimeImportResponse)
def import_rtsp_sources(db: DbSession) -> RtspRuntimeImportResponse:
    try:
        return import_rtsp_runtime_sources(
            db, settings.rtsp_sources_json, settings.default_frame_sample_rate
        )
    except RtspRuntimeImportError as exc:
        status_code = status.HTTP_409_CONFLICT if exc.conflict else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=status_code, detail=exc.issues) from exc
