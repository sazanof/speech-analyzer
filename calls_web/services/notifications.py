import logging
import smtplib
from email.message import EmailMessage
from typing import Optional

from sqlmodel import Session, select

from calls_web.models import Call, ScenarioOperation, Search, User
from calls_web.services.bitrix import BitrixClient, BitrixError
from calls_web.settings import settings

logger = logging.getLogger(__name__)


def send_mail(
    to: str,
    subject: str,
    body: str,
    attachments: Optional[list[tuple[str, bytes, str]]] = None,
) -> bool:
    if not settings.SMTP_HOST or not to:
        logger.info("SMTP is not configured; skip mail to %s", to)
        return False
    message = EmailMessage()
    message["From"] = settings.MAIL_FROM
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    for filename, content, mime_type in attachments or []:
        maintype, subtype = mime_type.split("/", 1)
        message.add_attachment(content, maintype=maintype, subtype=subtype, filename=filename)
    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=30) as smtp:
            if settings.SMTP_TLS:
                smtp.starttls()
            if settings.SMTP_USER:
                smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            smtp.send_message(message)
        return True
    except Exception as exc:
        logger.exception("Cannot send mail to %s: %s", to, exc)
        return False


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
        send_mail(
            user.email,
            f"Пропущенный звонок: {search.name}",
            f"Пропущенный звонок от {call.contact_phone_number}\n"
            f"Время: {call.start_time}\n"
            f"Поиск: {search.name}\n",
        )
