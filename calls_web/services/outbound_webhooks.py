import json
import logging
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import or_, update
from sqlmodel import Session, select

from calls_web.database import session_scope
from calls_web.models import Call, WebhookDelivery, WebhookSubscription
from calls_web.settings import settings

logger = logging.getLogger(__name__)

EVENT_TYPES = ("incoming", "outgoing", "start", "end", "finish", "lost", "record")

STATUS_PENDING = "pending"
STATUS_SENDING = "sending"
STATUS_SENT = "sent"
STATUS_FAILED = "failed"

MAX_ATTEMPTS = 5


def _parse_retry_delays(raw: str) -> tuple[int, ...]:
    delays: list[int] = []
    for part in str(raw or "").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            delays.append(max(0, int(float(part))))
        except ValueError:
            continue
    return tuple(delays) or (60,)


# Задержки перед повторной попыткой после 1..N-й неудачи (секунды).
RETRY_DELAYS = _parse_retry_delays(settings.OUTBOUND_WEBHOOK_RETRY_DELAYS)

# Максимум символов ответа получателя, который сохраняем в истории.
RESPONSE_EXCERPT_LIMIT = 2000


class DeliveryError(Exception):
    """Ошибка отправки исходящего вебхука."""

    def __init__(
        self,
        message: str,
        *,
        http_status: Optional[int] = None,
        response_excerpt: Optional[str] = None,
        terminal: bool = False,
    ):
        super().__init__(message)
        self.http_status = http_status
        self.response_excerpt = response_excerpt
        self.terminal = terminal


def _jsonable(value):
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def _call_snapshot(call: Call) -> dict:
    return _jsonable(call.model_dump())


def _max_attempts() -> int:
    try:
        return max(1, int(settings.OUTBOUND_WEBHOOK_MAX_ATTEMPTS))
    except (TypeError, ValueError):
        return MAX_ATTEMPTS


def enqueue_for_event(
    session: Session,
    event_type: str,
    call: Call,
    payload: dict,
) -> int:
    """Создаёт доставки по активным подпискам на событие.

    Вызывается в транзакции обработки входящего вебхука до commit: доставка
    появится только если событие успешно обработано и сохранено.
    """
    subscriptions = session.exec(
        select(WebhookSubscription).where(WebhookSubscription.is_active.is_(True))
    ).all()
    if not subscriptions:
        return 0

    now = datetime.now()
    created = 0
    for subscription in subscriptions:
        events = subscription.events or []
        if event_type not in events or not subscription.url:
            continue
        existing = session.exec(
            select(WebhookDelivery).where(
                WebhookDelivery.subscription_id == subscription.id,
                WebhookDelivery.event_type == event_type,
                WebhookDelivery.call_session_id == call.call_session_id,
            )
        ).first()
        if existing is not None:
            continue
        delivery = WebhookDelivery(
            subscription_id=subscription.id,
            user_id=subscription.user_id,
            event_type=event_type,
            call_session_id=call.call_session_id,
            call_id=call.id,
            url=subscription.url,
            payload={},
            status=STATUS_PENDING,
            attempts=0,
            max_attempts=_max_attempts(),
            next_attempt_at=now,
        )
        session.add(delivery)
        session.flush()
        delivery.payload = {
            "delivery_id": delivery.id,
            "event": event_type,
            "occurred_at": now.isoformat(timespec="milliseconds"),
            "call_id": call.id,
            "call_session_id": call.call_session_id,
            "call": _call_snapshot(call),
            "data": _jsonable(payload),
        }
        session.add(delivery)
        created += 1
    if created:
        session.flush()
    return created


def _excerpt(raw: bytes) -> Optional[str]:
    if not raw:
        return None
    text = raw.decode("utf-8", errors="replace").strip()
    if not text:
        return None
    return text[:RESPONSE_EXCERPT_LIMIT]


def send_delivery(snapshot: dict) -> tuple[int, Optional[str]]:
    """Отправляет обычный POST JSON. Ошибки пробрасываются как DeliveryError."""
    body = json.dumps(snapshot["payload"], ensure_ascii=False, default=str).encode("utf-8")
    request = urllib.request.Request(
        snapshot["url"],
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "CallsWebhook/1.0",
            "X-Webhook-Id": str(snapshot["id"]),
            "X-Webhook-Event": str(snapshot["event_type"]),
        },
    )
    timeout = settings.OUTBOUND_WEBHOOK_TIMEOUT
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = getattr(response, "status", None) or response.getcode()
            excerpt = _excerpt(response.read(2048))
            if 200 <= int(status) < 300:
                return int(status), excerpt
            raise DeliveryError(
                f"HTTP {status}",
                http_status=int(status),
                response_excerpt=excerpt,
                terminal=400 <= int(status) < 500 and int(status) not in (408, 429),
            )
    except urllib.error.HTTPError as exc:
        try:
            raw = exc.read(2048)
        except Exception:  # noqa: BLE001 - тело ответа не должно ломать доставку
            raw = b""
        excerpt = _excerpt(raw)
        terminal = 400 <= exc.code < 500 and exc.code not in (408, 429)
        raise DeliveryError(
            f"HTTP {exc.code}",
            http_status=exc.code,
            response_excerpt=excerpt,
            terminal=terminal,
        ) from exc
    except DeliveryError:
        raise
    except Exception as exc:  # noqa: BLE001 - сеть/таймаут/невалидный URL
        raise DeliveryError(f"{type(exc).__name__}: {exc}") from exc


def reset_stuck_deliveries() -> int:
    """Возвращает в очередь доставки, зависшие в sending после перезапуска."""
    now = datetime.now()
    count = 0
    with session_scope() as session:
        stuck = session.exec(
            select(WebhookDelivery).where(WebhookDelivery.status == STATUS_SENDING)
        ).all()
        for item in stuck:
            item.status = STATUS_PENDING
            item.next_attempt_at = now
            item.updated_at = now
            session.add(item)
            count += 1
    if count:
        logger.info("Возвращено в очередь исходящих вебхуков после перезапуска: %s", count)
    return count


def _claim_due_deliveries(limit: int) -> list[int]:
    now = datetime.now()
    claimed: list[int] = []
    with session_scope() as session:
        candidates = session.exec(
            select(WebhookDelivery)
            .where(
                WebhookDelivery.status == STATUS_PENDING,
                or_(
                    WebhookDelivery.next_attempt_at.is_(None),
                    WebhookDelivery.next_attempt_at <= now,
                ),
            )
            .order_by(WebhookDelivery.created_at, WebhookDelivery.id)
            .limit(limit)
        ).all()
        for item in candidates:
            result = session.execute(
                update(WebhookDelivery)
                .where(
                    WebhookDelivery.id == item.id,
                    WebhookDelivery.status == STATUS_PENDING,
                )
                .values(
                    status=STATUS_SENDING,
                    attempts=WebhookDelivery.attempts + 1,
                    last_attempt_at=now,
                    updated_at=now,
                )
            )
            if result.rowcount:
                claimed.append(item.id)
    return claimed


def _delivery_snapshot(delivery_id: int) -> Optional[dict]:
    with session_scope() as session:
        item = session.get(WebhookDelivery, delivery_id)
        if item is None or item.status != STATUS_SENDING:
            return None
        return {
            "id": item.id,
            "url": item.url,
            "event_type": item.event_type,
            "payload": item.payload,
            "attempts": item.attempts,
            "max_attempts": item.max_attempts,
        }


def _finish_delivery(
    delivery_id: int,
    *,
    http_status: Optional[int] = None,
    response_excerpt: Optional[str] = None,
    error: Optional[str] = None,
    terminal: bool = False,
) -> str:
    now = datetime.now()
    with session_scope() as session:
        item = session.get(WebhookDelivery, delivery_id)
        if item is None:
            return "missing"
        item.updated_at = now
        item.http_status = http_status
        if response_excerpt is not None:
            item.response_excerpt = response_excerpt[:4000]
        if error is None:
            item.status = STATUS_SENT
            item.delivered_at = now
            item.next_attempt_at = None
            item.last_error = None
            session.add(item)
            return STATUS_SENT
        item.last_error = error[:4000]
        if terminal or item.attempts >= item.max_attempts:
            item.status = STATUS_FAILED
            item.next_attempt_at = None
            session.add(item)
            return STATUS_FAILED
        delays = RETRY_DELAYS or (60,)
        index = min(max(item.attempts - 1, 0), len(delays) - 1)
        item.status = STATUS_PENDING
        item.next_attempt_at = now + timedelta(seconds=delays[index])
        session.add(item)
        return STATUS_PENDING


def _process_claimed_delivery(delivery_id: int) -> str:
    snapshot = _delivery_snapshot(delivery_id)
    if snapshot is None:
        return "skipped"
    error: Optional[str] = None
    terminal = False
    http_status: Optional[int] = None
    response_excerpt: Optional[str] = None
    try:
        http_status, response_excerpt = send_delivery(snapshot)
    except DeliveryError as exc:
        error = str(exc)
        terminal = exc.terminal
        http_status = exc.http_status
        response_excerpt = exc.response_excerpt
    except Exception as exc:  # noqa: BLE001 - сохраняем любую ошибку отправки в БД
        error = f"{type(exc).__name__}: {exc}"
    if error:
        logger.warning(
            "Не удалось отправить вебхук %s на %s: %s",
            delivery_id,
            snapshot["url"],
            error,
        )
    return _finish_delivery(
        delivery_id,
        http_status=http_status,
        response_excerpt=response_excerpt,
        error=error,
        terminal=terminal,
    )


def process_due_deliveries(limit: int = 50) -> dict:
    """Обрабатывает пачку готовых к отправке исходящих вебхуков."""
    ids = _claim_due_deliveries(limit)
    result = {"claimed": len(ids), "sent": 0, "failed": 0, "retried": 0}
    for delivery_id in ids:
        status = _process_claimed_delivery(delivery_id)
        if status == STATUS_SENT:
            result["sent"] += 1
        elif status == STATUS_FAILED:
            result["failed"] += 1
        elif status == STATUS_PENDING:
            result["retried"] += 1
    return result


def retry_delivery(
    session: Session, delivery_id: int, user_id: Optional[int] = None
) -> Optional[WebhookDelivery]:
    item = session.get(WebhookDelivery, delivery_id)
    if item is None:
        return None
    if user_id is not None and item.user_id != user_id:
        return None
    if item.status not in (STATUS_FAILED, STATUS_PENDING):
        raise ValueError("Повторить можно только ожидающую или ошибочную доставку")
    now = datetime.now()
    item.status = STATUS_PENDING
    item.attempts = 0
    item.next_attempt_at = now
    item.last_error = None
    item.delivered_at = None
    item.http_status = None
    item.response_excerpt = None
    item.updated_at = now
    session.add(item)
    session.flush()
    return item
