import logging
import time

from app.core.config import settings
from app.core.logging import configure_logging
from app.db.session import SessionLocal
from app.services.retention_cleanup import run_retention_cleanup

logger = logging.getLogger("app.retention_worker")


def run_forever() -> None:
    configure_logging(settings.log_level)
    interval_seconds = settings.retention_cleanup_interval_seconds
    logger.info(
        "retention_worker_started",
        extra={
            "retention_hours": settings.rtsp_frame_retention_hours,
            "interval_seconds": interval_seconds,
        },
    )
    while True:
        with SessionLocal() as db:
            response = run_retention_cleanup(db, actor="system-retention-worker")
            logger.info(
                "retention_cleanup_completed",
                extra={
                    "source_count": response.source_count,
                    "total_pruned_frames": response.total_pruned_frames,
                    "total_deleted_files": response.total_deleted_files,
                    "total_missing_files": response.total_missing_files,
                },
            )
        time.sleep(interval_seconds)


if __name__ == "__main__":
    run_forever()
