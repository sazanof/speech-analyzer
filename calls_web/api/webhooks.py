import ipaddress
import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from calls_web.database import get_session
from calls_web.models import WebhookEvent
from calls_web.services.novofon import handle_event
from calls_web.services.outbound_webhook_worker import wake_outbound_webhook_worker
from calls_web.services.outbound_webhooks import enqueue_for_event
from calls_web.services.webhook_log import log_webhook
from calls_web.settings import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/novofon/webhook", tags=["novofon"])


def _is_allowed(ip: str) -> bool:
    allowed = [item.strip() for item in settings.NOVOFON_ALLOWED_IPS.split(",") if item.strip()]
    if not allowed:
        return True
    if ip in allowed:
        return True
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return False
    for item in allowed:
        try:
            if "/" in item:
                if address in ipaddress.ip_network(item, strict=False):
                    return True
            elif address == ipaddress.ip_address(item):
                return True
        except ValueError:
            continue
    return False


def _client_ip(request: Request) -> str:
    if settings.TRUST_PROXY_HEADERS:
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else ""


def _check_ip(request: Request) -> None:
    if not _is_allowed(_client_ip(request)):
        raise HTTPException(status_code=403, detail=f"IP {_client_ip(request)} is not allowed")


def _event_key(payload: dict) -> Optional[int]:
    value = payload.get("call_session_id")
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _dispatch(event_type: str, request: Request, payload: dict, session: Session):
    _check_ip(request)
    call_session_id = _event_key(payload)
    if call_session_id is None:
        log_webhook(
            event_type=event_type,
            payload=payload,
            request=request,
            status="failed",
            error="call_session_id is required",
        )
        raise HTTPException(status_code=422, detail="call_session_id is required")

    log_webhook(event_type=event_type, payload=payload, request=request, status="received")

    event = session.exec(
        select(WebhookEvent).where(
            WebhookEvent.call_session_id == call_session_id,
            WebhookEvent.event_type == event_type,
        )
    ).first()

    if event is not None and event.processed_at is not None:
        log_webhook(
            event_type=event_type,
            payload=payload,
            request=request,
            status="duplicate",
            duplicate=True,
        )
        return {"success": True, "duplicate": True}

    if event is None:
        event = WebhookEvent(
            call_session_id=call_session_id,
            event_type=event_type,
            payload=payload,
        )
        session.add(event)
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            event = session.exec(
                select(WebhookEvent).where(
                    WebhookEvent.call_session_id == call_session_id,
                    WebhookEvent.event_type == event_type,
                )
            ).first()
        session.refresh(event)

    try:
        call = handle_event(session, event_type, payload)
        event.processed_at = datetime.now()
        event.error = None
        session.add(event)
        queued = 0
        if call is not None:
            queued = enqueue_for_event(session, event_type, call, payload)
        session.commit()
        if queued:
            wake_outbound_webhook_worker()
        log_webhook(
            event_type=event_type,
            payload=payload,
            request=request,
            status="success",
            call_id=call.id if call else None,
        )
        return {"success": call.id if call else True}
    except Exception as exc:
        session.rollback()
        event = session.get(WebhookEvent, event.id)
        if event is not None:
            event.error = str(exc)[:4000]
            session.add(event)
            session.commit()
        log_webhook(
            event_type=event_type,
            payload=payload,
            request=request,
            status="failed",
            error=str(exc),
        )
        logger.exception("Novofon webhook %s failed", event_type)
        raise HTTPException(status_code=500, detail="Webhook processing failed") from exc


@router.post("/incoming")
def incoming(request: Request, payload: dict, session: Session = Depends(get_session)):
    return _dispatch("incoming", request, payload, session)


@router.post("/outgoing")
def outgoing(request: Request, payload: dict, session: Session = Depends(get_session)):
    return _dispatch("outgoing", request, payload, session)


@router.post("/start")
def start(request: Request, payload: dict, session: Session = Depends(get_session)):
    return _dispatch("start", request, payload, session)


@router.post("/end")
def end(request: Request, payload: dict, session: Session = Depends(get_session)):
    return _dispatch("end", request, payload, session)


@router.post("/finish")
def finish(request: Request, payload: dict, session: Session = Depends(get_session)):
    return _dispatch("finish", request, payload, session)


@router.post("/lost")
def lost(request: Request, payload: dict, session: Session = Depends(get_session)):
    return _dispatch("lost", request, payload, session)


@router.post("/record")
def record(request: Request, payload: dict, session: Session = Depends(get_session)):
    return _dispatch("record", request, payload, session)
