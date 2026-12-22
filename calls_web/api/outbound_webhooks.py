from datetime import datetime
from typing import Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlmodel import select

from calls_web.auth import require_moderator
from calls_web.database import session_scope
from calls_web.models import User, WebhookDelivery, WebhookSubscription
from calls_web.services.outbound_webhook_worker import wake_outbound_webhook_worker
from calls_web.services.outbound_webhooks import (
    EVENT_TYPES,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_SENDING,
    STATUS_SENT,
    retry_delivery,
)

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


class WebhookSettingsPayload(BaseModel):
    url: str = ""
    events: list[str] = []
    is_active: bool = True


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value else None


def _serialize_subscription(subscription: Optional[WebhookSubscription]) -> dict:
    if subscription is None:
        return {
            "url": "",
            "events": [],
            "is_active": False,
            "available_events": list(EVENT_TYPES),
        }
    return {
        "url": subscription.url or "",
        "events": subscription.events or [],
        "is_active": bool(subscription.is_active),
        "available_events": list(EVENT_TYPES),
    }


def _serialize_delivery(item: WebhookDelivery, include_payload: bool = False) -> dict:
    payload = {
        "id": item.id,
        "event_type": item.event_type,
        "call_session_id": item.call_session_id,
        "call_id": item.call_id,
        "url": item.url,
        "status": item.status,
        "attempts": item.attempts,
        "max_attempts": item.max_attempts,
        "next_attempt_at": _iso(item.next_attempt_at),
        "last_attempt_at": _iso(item.last_attempt_at),
        "delivered_at": _iso(item.delivered_at),
        "http_status": item.http_status,
        "last_error": item.last_error,
        "response_excerpt": item.response_excerpt,
        "created_at": _iso(item.created_at),
        "updated_at": _iso(item.updated_at),
    }
    if include_payload:
        payload["payload"] = item.payload
    return payload


def _find_subscription(session, user_id: int) -> Optional[WebhookSubscription]:
    return session.exec(
        select(WebhookSubscription).where(WebhookSubscription.user_id == user_id)
    ).first()


def _find_delivery(session, delivery_id: int, user_id: int) -> Optional[WebhookDelivery]:
    item = session.get(WebhookDelivery, delivery_id)
    if item is None or item.user_id != user_id:
        return None
    return item


@router.get("/settings")
def get_settings(user: User = Depends(require_moderator)):
    with session_scope() as session:
        return _serialize_subscription(_find_subscription(session, user.id))


@router.put("/settings")
def update_settings(
    payload: WebhookSettingsPayload,
    user: User = Depends(require_moderator),
):
    url = (payload.url or "").strip()
    if url:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise HTTPException(
                status_code=422,
                detail="URL должен начинаться с http:// или https:// и содержать адрес",
            )
    if payload.is_active and not url:
        raise HTTPException(status_code=422, detail="Укажите URL для вебхуков")

    events: list[str] = []
    for event in payload.events or []:
        value = str(event).strip()
        if value and value not in events:
            events.append(value)
    invalid = [event for event in events if event not in EVENT_TYPES]
    if invalid:
        raise HTTPException(
            status_code=422,
            detail=f"Неизвестные события: {', '.join(invalid)}",
        )

    with session_scope() as session:
        subscription = _find_subscription(session, user.id)
        if subscription is None:
            subscription = WebhookSubscription(user_id=user.id, url="", events=[], is_active=False)
            session.add(subscription)
        now = datetime.now()
        subscription.url = url
        subscription.events = events
        subscription.is_active = bool(payload.is_active)
        subscription.updated_at = now
        session.add(subscription)
        session.flush()
        result = _serialize_subscription(subscription)
    return {"success": True, **result}


@router.get("/deliveries")
def list_deliveries(
    limit: int = 100,
    offset: int = 0,
    status: Optional[str] = None,
    event_type: Optional[str] = None,
    include_payload: bool = False,
    user: User = Depends(require_moderator),
):
    limit = min(max(int(limit or 100), 1), 500)
    offset = max(int(offset or 0), 0)
    with session_scope() as session:
        conditions = [WebhookDelivery.user_id == user.id]
        if status:
            conditions.append(WebhookDelivery.status == status)
        if event_type:
            conditions.append(WebhookDelivery.event_type == event_type)
        total = session.exec(
            select(func.count(WebhookDelivery.id)).where(*conditions)
        ).one()
        items = session.exec(
            select(WebhookDelivery)
            .where(*conditions)
            .order_by(WebhookDelivery.created_at.desc(), WebhookDelivery.id.desc())
            .offset(offset)
            .limit(limit)
        ).all()
        rows = session.exec(
            select(WebhookDelivery.status, func.count(WebhookDelivery.id))
            .where(WebhookDelivery.user_id == user.id)
            .group_by(WebhookDelivery.status)
        ).all()
        counts = {key: value for key, value in rows}
        serialized = [_serialize_delivery(item, include_payload) for item in items]
    return {
        "items": serialized,
        "total": total,
        "stats": {
            "pending": counts.get(STATUS_PENDING, 0),
            "sending": counts.get(STATUS_SENDING, 0),
            "sent": counts.get(STATUS_SENT, 0),
            "failed": counts.get(STATUS_FAILED, 0),
        },
    }


@router.get("/deliveries/{delivery_id}")
def get_delivery(
    delivery_id: int,
    user: User = Depends(require_moderator),
):
    with session_scope() as session:
        item = _find_delivery(session, delivery_id, user.id)
        if item is None:
            raise HTTPException(status_code=404, detail="Доставка не найдена")
        return _serialize_delivery(item, include_payload=True)


@router.post("/deliveries/{delivery_id}/retry")
def retry_delivery_endpoint(
    delivery_id: int,
    user: User = Depends(require_moderator),
):
    with session_scope() as session:
        item = _find_delivery(session, delivery_id, user.id)
        if item is None:
            raise HTTPException(status_code=404, detail="Доставка не найдена")
        try:
            retry_delivery(session, delivery_id, user.id)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
    wake_outbound_webhook_worker()
    return {"success": True}
