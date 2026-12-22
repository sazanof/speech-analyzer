import base64
import logging
import smtplib
from datetime import datetime, timedelta
from email.message import EmailMessage
from typing import Optional

from sqlalchemy import or_, update
from sqlmodel import Session, select

from calls_web.database import session_scope
from calls_web.models import Call, Notification, ScenarioOperation, Search, User
from calls_web.services.bitrix import BitrixClient, BitrixError
from calls_web.settings import settings

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
# Задержки перед повторной попыткой после 1..4-й неудачи (секунды).
RETRY_DELAYS = (60, 300, 900, 3600, 21600)

STATUS_PENDING = "pending"
STATUS_SENDING = "sending"
STATUS_SENT = "sent"
STATUS_FAILED = "failed"


class NotificationSendError(Exception):
    """Ошибка отправки уведомления."""


class SmtpNotConfiguredError(NotificationSendError):
    """SMTP не настроен — повторять попытку бессмысленно."""


def email_config() -> dict:
    return {
        "configured": bool(settings.SMTP_HOST),
        "host": settings.SMTP_HOST,
        "port": settings.SMTP_PORT,
        "from": settings.MAIL_FROM,
        "tls": bool(settings.SMTP_TLS),
        "auth": bool(settings.SMTP_USER),
    }


def enqueue_notification(
    session: Session,
    *,
    event_type: str,
    recipient: str,
    subject: str,
    body: str,
    channel: str = "email",
    user_id: Optional[int] = None,
    payload: Optional[dict] = None,
    attachments: Optional[list[dict]] = None,
    dedupe_key: Optional[str] = None,
    max_attempts: int = MAX_ATTEMPTS,
    next_attempt_at: Optional[datetime] = None,
) -> Notification:
    """Ставит уведомление в очередь. Сеть здесь не используется."""
    if dedupe_key:
        existing = session.exec(
            select(Notification).where(Notification.dedupe_key == dedupe_key)
        ).first()
        if existing is not None:
            return existing
    notification = Notification(
        channel=channel,
        event_type=event_type,
        recipient=recipient,
        user_id=user_id,
        subject=subject,
        body=body,
        payload=payload,
        attachments=attachments,
        status=STATUS_PENDING,
        attempts=0,
        max_attempts=max(1, int(max_attempts)),
        dedupe_key=dedupe_key,
        next_attempt_at=next_attempt_at or datetime.now(),
    )
    session.add(notification)
    session.flush()
    return notification


def _send_email(snapshot: dict) -> None:
    recipient = snapshot["recipient"]
    if not settings.SMTP_HOST:
        raise SmtpNotConfiguredError("SMTP не настроен: CALLS_SMTP_HOST не задан")
    if not recipient:
        raise NotificationSendError("Не указан получатель письма")
    message = EmailMessage()
    message["From"] = settings.MAIL_FROM
    message["To"] = recipient
    message["Subject"] = snapshot["subject"] or ""
    message.set_content(snapshot["body"] or "")
    for item in snapshot["attachments"] or []:
        try:
            content = base64.b64decode(item.get("content_base64") or "")
        except Exception as exc:  # noqa: BLE001 - вложение уже повреждено в БД
            raise NotificationSendError(f"Некорректное вложение: {exc}") from exc
        mime_type = item.get("mime_type") or "application/octet-stream"
        if "/" not in mime_type:
            mime_type = "application/octet-stream"
        maintype, subtype = mime_type.split("/", 1)
        message.add_attachment(
            content,
            maintype=maintype,
            subtype=subtype,
            filename=item.get("filename") or "attachment",
        )
    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=30) as smtp:
        if settings.SMTP_TLS:
            smtp.starttls()
        if settings.SMTP_USER:
            smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        smtp.send_message(message)


def send_notification(snapshot: dict) -> None:
    """Отправляет уведомление через канал. Ошибки пробрасываются вызывающему."""
    channel = snapshot.get("channel") or "email"
    if channel == "email":
        _send_email(snapshot)
        return
    raise NotificationSendError(f"Неизвестный канал уведомлений: {channel}")


def reset_stuck_notifications() -> int:
    """Возвращает в очередь уведомления, зависшие в sending после перезапуска."""
    now = datetime.now()
    count = 0
    with session_scope() as session:
        stuck = session.exec(
            select(Notification).where(Notification.status == STATUS_SENDING)
        ).all()
        for item in stuck:
            item.status = STATUS_PENDING
            item.next_attempt_at = now
            item.updated_at = now
            session.add(item)
            count += 1
    if count:
        logger.info("Возвращено в очередь уведомлений после перезапуска: %s", count)
    return count


def _claim_due_notifications(limit: int) -> list[int]:
    now = datetime.now()
    claimed: list[int] = []
    with session_scope() as session:
        candidates = session.exec(
            select(Notification)
            .where(
                Notification.status == STATUS_PENDING,
                or_(
                    Notification.next_attempt_at.is_(None),
                    Notification.next_attempt_at <= now,
                ),
            )
            .order_by(Notification.created_at, Notification.id)
            .limit(limit)
        ).all()
        for item in candidates:
            result = session.execute(
                update(Notification)
                .where(
                    Notification.id == item.id,
                    Notification.status == STATUS_PENDING,
                )
                .values(
                    status=STATUS_SENDING,
                    attempts=Notification.attempts + 1,
                    last_attempt_at=now,
                    updated_at=now,
                )
            )
            if result.rowcount:
                claimed.append(item.id)
    return claimed


def _notification_snapshot(notification_id: int) -> Optional[dict]:
    with session_scope() as session:
        item = session.get(Notification, notification_id)
        if item is None or item.status != STATUS_SENDING:
            return None
        return {
            "id": item.id,
            "channel": item.channel,
            "recipient": item.recipient,
            "subject": item.subject,
            "body": item.body,
            "attachments": item.attachments,
            "attempts": item.attempts,
            "max_attempts": item.max_attempts,
        }


def _finish_notification(
    notification_id: int,
    *,
    error: Optional[str] = None,
    terminal: bool = False,
) -> str:
    now = datetime.now()
    with session_scope() as session:
        item = session.get(Notification, notification_id)
        if item is None:
            return "missing"
        item.updated_at = now
        if error is None:
            item.status = STATUS_SENT
            item.sent_at = now
            item.next_attempt_at = None
            item.last_error = None
            # Вложения больше не нужны — не копим их в БД.
            item.attachments = None
            session.add(item)
            return STATUS_SENT
        item.last_error = error[:4000]
        if terminal or item.attempts >= item.max_attempts:
            item.status = STATUS_FAILED
            item.next_attempt_at = None
            # После исчерпания попыток вложение тоже очищаем.
            item.attachments = None
            session.add(item)
            return STATUS_FAILED
        index = min(max(item.attempts - 1, 0), len(RETRY_DELAYS) - 1)
        item.status = STATUS_PENDING
        item.next_attempt_at = now + timedelta(seconds=RETRY_DELAYS[index])
        session.add(item)
        return STATUS_PENDING


def _process_claimed_notification(notification_id: int) -> str:
    snapshot = _notification_snapshot(notification_id)
    if snapshot is None:
        return "skipped"
    error: Optional[str] = None
    terminal = False
    try:
        send_notification(snapshot)
    except NotificationSendError as exc:
        error = str(exc)
        terminal = True
    except Exception as exc:  # noqa: BLE001 - сохраняем любую ошибку отправки в БД
        error = f"{type(exc).__name__}: {exc}"
    if error:
        logger.warning(
            "Не удалось отправить уведомление %s на %s: %s",
            notification_id,
            snapshot["recipient"],
            error,
        )
    return _finish_notification(notification_id, error=error, terminal=terminal)


def process_due_notifications(limit: int = 50) -> dict:
    """Обрабатывает пачку готовых к отправке уведомлений."""
    ids = _claim_due_notifications(limit)
    result = {"claimed": len(ids), "sent": 0, "failed": 0, "retried": 0}
    for notification_id in ids:
        status = _process_claimed_notification(notification_id)
        if status == STATUS_SENT:
            result["sent"] += 1
        elif status == STATUS_FAILED:
            result["failed"] += 1
        elif status == STATUS_PENDING:
            result["retried"] += 1
    return result


def retry_notification(session: Session, notification_id: int) -> Optional[Notification]:
    item = session.get(Notification, notification_id)
    if item is None:
        return None
    if item.status not in (STATUS_FAILED, STATUS_PENDING):
        raise ValueError("Повторить можно только ожидающее или ошибочное уведомление")
    now = datetime.now()
    item.status = STATUS_PENDING
    item.attempts = 0
    item.next_attempt_at = now
    item.last_error = None
    item.sent_at = None
    item.updated_at = now
    session.add(item)
    session.flush()
    return item


def retry_failed_notifications(session: Session) -> int:
    now = datetime.now()
    items = session.exec(
        select(Notification).where(Notification.status == STATUS_FAILED)
    ).all()
    for item in items:
        item.status = STATUS_PENDING
        item.attempts = 0
        item.next_attempt_at = now
        item.last_error = None
        item.sent_at = None
        item.updated_at = now
        session.add(item)
    session.flush()
    return len(items)


def _matching_searches(session: Session, call: Call) -> list[Search]:
    searches = session.exec(select(Search).where(Search.notifications.is_(True))).all()
    result = []
    for search in searches:
        if call.virtual_phone_number_id and (search.numbers or []) and call.virtual_phone_number_id not in search.numbers:
            continue
        if call.scenario_id and (search.scenarios or []) and call.scenario_id not in search.scenarios:
            continue
        if call.last_scenario_operation_id and (search.operations or []) and call.last_scenario_operation_id not in search.operations:
            continue
        if call.employee_id and (search.employees or []) and call.employee_id not in search.employees:
            continue
        result.append(search)
    return result


def notify_lost_call(session: Session, call: Call) -> None:
    operation = None
    if call.last_scenario_operation_id is not None:
        operation = session.exec(
            select(ScenarioOperation).where(
                ScenarioOperation.operation_id == call.last_scenario_operation_id
            )
        ).first()

    if operation is not None and operation.b24_created_by and operation.b24_responsible_id:
        created_by_user = session.get(User, operation.b24_created_by)
        responsible_user = session.get(User, operation.b24_responsible_id)
        created_by = created_by_user.bitrix_id if created_by_user else None
        responsible_by = responsible_user.bitrix_id if responsible_user else None
        if created_by and responsible_by:
            try:
                BitrixClient().add_task(
                    title=f"Пропущенный звонок от {call.contact_phone_number}",
                    description=f"Звонок {call.call_session_id} от {call.start_time}",
                    created_by=int(created_by),
                    responsible_by=int(responsible_by),
                    deadline=call.start_time,
                )
            except BitrixError as exc:
                logger.warning("Cannot create Bitrix task for call %s: %s", call.id, exc)

    for search in _matching_searches(session, call):
        user = session.get(User, search.user_id)
        if user is None or not user.email:
            continue
        enqueue_notification(
            session,
            event_type="lost_call",
            recipient=user.email,
            user_id=user.id,
            subject=f"Пропущенный звонок: {search.name}",
            body=(
                f"Пропущенный звонок от {call.contact_phone_number}\n"
                f"Время: {call.start_time}\n"
                f"Поиск: {search.name}\n"
            ),
            payload={"call_id": call.id, "call_session_id": call.call_session_id, "search_id": search.id},
            dedupe_key=f"lost_call:{call.call_session_id}:{search.id}:{user.email}",
        )
