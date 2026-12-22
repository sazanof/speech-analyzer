import json
import logging
import sys
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Optional

from fastapi import Request

from calls_web.settings import settings

BASE_DIR = Path(__file__).resolve().parents[2]
logger = logging.getLogger("calls_web.webhooks")
logger.setLevel(logging.INFO)
logger.propagate = False


def _log_path() -> Path:
    path = Path(settings.WEBHOOK_LOG_FILE)
    return path if path.is_absolute() else BASE_DIR / path


def _ensure_handler() -> None:
    if not settings.WEBHOOK_LOG_ENABLED:
        return
    # Страховка: внешняя конфигурация logging могла отключить логгер.
    logger.disabled = False
    if logger.handlers:
        return
    path = _log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        path,
        maxBytes=settings.WEBHOOK_LOG_MAX_BYTES,
        backupCount=settings.WEBHOOK_LOG_BACKUPS,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    try:
        path.chmod(0o640)
    except OSError:
        pass


def log_webhook(
    *,
    event_type: str,
    payload: dict,
    request: Request,
    status: str,
    call_id: Optional[int] = None,
    duplicate: bool = False,
    error: Optional[str] = None,
) -> None:
    if not settings.WEBHOOK_LOG_ENABLED:
        return
    _ensure_handler()
    client_ip = request.client.host if request.client else None
    record: dict[str, Any] = {
        "timestamp": datetime.now().isoformat(timespec="milliseconds"),
        "event": event_type,
        "status": status,
        "duplicate": duplicate,
        "call_session_id": payload.get("call_session_id"),
        "call_id": call_id,
        "ip": client_ip,
        "user_agent": request.headers.get("user-agent"),
        "payload": payload,
    }
    if error:
        record["error"] = error[:4000]
    try:
        logger.info(json.dumps(record, ensure_ascii=False, default=str))
    except Exception as exc:
        # Logging must never break webhook processing, but the reason should
        # still be visible in container stderr.
        print(f"webhook log error: {exc}", file=sys.stderr)
