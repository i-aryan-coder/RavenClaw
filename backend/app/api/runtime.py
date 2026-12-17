from fastapi import APIRouter, Depends

from app.core.config import settings
from app.core.security import require_api_key
from app.schemas import RtspRuntimePreviewResponse
from app.services.rtsp_runtime_config import build_rtsp_runtime_preview

router = APIRouter(prefix="/runtime", tags=["runtime"], dependencies=[Depends(require_api_key)])


@router.get("/rtsp-sources/preview", response_model=RtspRuntimePreviewResponse)
def preview_rtsp_sources() -> RtspRuntimePreviewResponse:
    return build_rtsp_runtime_preview(settings.rtsp_sources_json)
