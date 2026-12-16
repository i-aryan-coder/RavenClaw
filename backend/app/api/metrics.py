from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.security import require_api_key
from app.db.session import get_db
from app.schemas import SystemMetricsOverview
from app.services.metrics_service import build_system_metrics_overview

router = APIRouter(prefix="/metrics", tags=["metrics"], dependencies=[Depends(require_api_key)])
DbSession = Annotated[Session, Depends(get_db)]


@router.get("/overview", response_model=SystemMetricsOverview)
def get_metrics_overview(db: DbSession) -> SystemMetricsOverview:
    return build_system_metrics_overview(db)
