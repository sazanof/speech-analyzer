from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_
from sqlmodel import select

from calls_web.auth import require_admin
from calls_web.database import session_scope
from calls_web.models import Notification, User
from calls_web.services.notification_worker import wake_notification_worker
from calls_web.services.notifications import (
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_SENDING,
    STATUS_SENT,
    email_config,
    retry_failed_notifications,
    retry_notification,
)

router = APIRouter(prefix="/admin/notifications", tags=["notifications"])


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def _serialize(item: Notification) -> dict:
    attachments = item.attachments or []
    return {
        "id": item.id,
        "channel": item.channel,
        "event_type": item.event_type,
        "recipient": item.recipient,
        "user_id": item.user_id,
        "subject": item.subject,
        "body": item.body,
        "payload": item.payload,
        "attachment_names": [entry.get("filename") for entry in attachments if isinstance(entry, dict)],
        "has_attachments": bool(attachments),
        "status": item.status,
        "attempts": item.attempts,
        "max_attempts": item.max_attempts,
        "last_error": item.last_error,
        "next_attempt_at": _iso(item.next_attempt_at),
        "last_attempt_at": _iso(item.last_attempt_at),
        "sent_at": _iso(item.sent_at),
        "created_at": _iso(item.created_at),
        "updated_at": _iso(item.updated_at),
        "dedupe_key": item.dedupe_key,
    }


@router.get("")
def notifications(
    limit: int = 200,
    status: str | None = None,
    event_type: str | None = None,
    channel: str | None = None,
    q: str | None = None,
    _user: User = Depends(require_admin),
):
    limit = max(1, min(limit, 500))
    with session_scope() as session:
        statement = select(Notification)
        if status:
            statement = statement.where(Notification.status == status)
        if event_type:
            statement = statement.where(Notification.event_type == event_type)
        if channel:
            statement = statement.where(Notification.channel == channel)
        if q:
            like = f"%{q.strip()}%"
            statement = statement.where(
                or_(
                    Notification.recipient.ilike(like),
                    Notification.subject.ilike(like),
                    Notification.body.ilike(like),
                )
            )
        items = session.exec(
            statement.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit)
        ).all()
        rows = session.exec(
            select(Notification.status, func.count(Notification.id)).group_by(Notification.status)
        ).all()
        counts = {key: value for key, value in rows}
        serialized = [_serialize(item) for item in items]
    return {
        "items": serialized,
        "stats": {
            "pending": counts.get(STATUS_PENDING, 0),
            "sending": counts.get(STATUS_SENDING, 0),
            "sent": counts.get(STATUS_SENT, 0),
            "failed": counts.get(STATUS_FAILED, 0),
        },
        "smtp": email_config(),
    }


@router.post("/process")
def process_now(_user: User = Depends(require_admin)):
    wake_notification_worker()
    return {"success": True}


@router.post("/retry-failed")
def retry_all_failed(_user: User = Depends(require_admin)):
    with session_scope() as session:
        count = retry_failed_notifications(session)
    if count:
        wake_notification_worker()
    return {"success": True, "queued": count}


@router.post("/{notification_id}/retry")
def retry(notification_id: int, _user: User = Depends(require_admin)):
    with session_scope() as session:
        item = session.get(Notification, notification_id)
        if item is None:
            raise HTTPException(status_code=404, detail="Notification not found")
        try:
            retry_notification(session, notification_id)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
    wake_notification_worker()
    return {"success": True}
