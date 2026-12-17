from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import require_api_key
from app.db.session import get_db
from app.schemas import RetentionCleanupRequest, RetentionCleanupResponse
from app.services.retention_cleanup import RetentionCleanupInputError, run_retention_cleanup

router = APIRouter(
    prefix="/maintenance", tags=["maintenance"], dependencies=[Depends(require_api_key)]
)
DbSession = Annotated[Session, Depends(get_db)]


@router.post("/retention/cleanup", response_model=RetentionCleanupResponse)
def cleanup_retention(
    payload: RetentionCleanupRequest, db: DbSession
) -> RetentionCleanupResponse:
    try:
        return run_retention_cleanup(
            db,
            retention_hours=payload.retention_hours,
            source_ids=payload.source_ids,
            actor=payload.actor,
        )
    except RetentionCleanupInputError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
