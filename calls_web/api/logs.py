from fastapi import APIRouter, Depends

from calls_web.auth import require_admin
from calls_web.models import User
from calls_web.services.logs import log_files, tail_webhooks
from calls_web.settings import settings

router = APIRouter(prefix="/admin/logs", tags=["logs"])


@router.get("/webhooks")
def webhook_logs(
    limit: int = settings.WEBHOOK_LOG_LIMIT,
    event: str | None = None,
    status: str | None = None,
    q: str | None = None,
    _user: User = Depends(require_admin),
):
    limit = max(1, min(limit, 1000))
    return {
        "items": tail_webhooks(limit=limit, event_type=event, status=status, query=q),
        "files": log_files(),
        "log_file": settings.WEBHOOK_LOG_FILE,
        "rotation": {
            "max_bytes": settings.WEBHOOK_LOG_MAX_BYTES,
            "backups": settings.WEBHOOK_LOG_BACKUPS,
        },
    }


@router.get("/webhooks/files")
def webhook_log_files(_user: User = Depends(require_admin)):
    return log_files()
