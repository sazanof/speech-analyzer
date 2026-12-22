import logging
from datetime import datetime, timedelta
from typing import Any, Optional

from sqlalchemy import or_
from sqlmodel import Session, select

from calls_web.models import Call, Employee

logger = logging.getLogger(__name__)

# Окно, в течение которого потерянный звонок ещё можно закрыть ответом
# клиента или перезвоном оператора.
ANSWER_WINDOW = timedelta(hours=24)


def _employee_ids(values: Any) -> list[int]:
    """Приводит employee_ids из webhook/импорта к списку int, игнорируя мусор."""
    result: list[int] = []
    for value in values or []:
        try:
            result.append(int(value))
        except (TypeError, ValueError):
            continue
    return result


def _employee_db_ids(session: Session, values: Any) -> list[int]:
    employee_ids = _employee_ids(values)
    if not employee_ids:
        return []
    employees = session.exec(
        select(Employee).where(Employee.employee_id.in_(employee_ids))
    ).all()
    return [employee.id for employee in employees]


def _find_answered(
    session: Session, call: Call, window_end: datetime
) -> Optional[Call]:
    """Принятый входящий с того же номера: клиент дозвонился сам."""
    return session.exec(
        select(Call)
        .where(
            # «received» ставится по завершении, answer_time — сразу при ответе,
            # поэтому учитываем оба признака (в т.ч. звонок ещё в процессе).
            or_(Call.call_status == "received", Call.answer_time.is_not(None)),
            Call.direction == "in",
            Call.contact_phone_number == call.contact_phone_number,
            Call.start_time >= call.start_time,
            Call.start_time <= window_end,
        )
        .order_by(Call.start_time)
    ).first()


def _find_callback(
    session: Session, call: Call, employee_db_ids: list[int], window_end: datetime
) -> Optional[Call]:
    """Успешный исходящий перезвон от сотрудника группы потерянного звонка."""
    if not employee_db_ids:
        return None
    return session.exec(
        select(Call)
        .where(
            or_(Call.call_status == "received", Call.answer_time.is_not(None)),
            Call.direction == "out",
            Call.contact_phone_number == call.contact_phone_number,
            Call.employee_id.in_(employee_db_ids),
            Call.start_time >= call.start_time,
            Call.start_time <= window_end,
        )
        .order_by(Call.start_time)
    ).first()


def check_unique_lost(session: Session) -> int:
    """Порт App\\Console\\Commands\\CheckUniqueLostCalls.

    Потерянный входящий звонок считается «неуникальным», если в течение суток
    после него клиент дозвонился (принятый входящий) или оператор группы
    перезвонил ему успешным исходящим. Иначе через сутки звонок помечается
    уникальной потерей.
    """
    calls = session.exec(
        select(Call)
        .where(
            Call.call_status == "lost",
            Call.direction == "in",
            or_(Call.checked.is_(False), Call.checked.is_(None)),
        )
        .order_by(Call.start_time)
    ).all()

    now = datetime.now()
    processed = 0
    for call in calls:
        if call.related_call_id is not None or not call.start_time:
            continue

        window_end = call.start_time + ANSWER_WINDOW

        answered = _find_answered(session, call, window_end)
        if answered is not None:
            answered.related_call_id = call.id
            call.checked = True
            session.add(answered)
            session.add(call)
            processed += 1
            continue

        # Пустое employee_ids не мешает проверить ответ клиента, но перезвон
        # без группы проверить нельзя.
        callback = _find_callback(
            session, call, _employee_db_ids(session, call.employee_ids), window_end
        )
        if callback is not None:
            callback.related_call_id = call.id
            call.checked = True
            session.add(callback)
            session.add(call)
            processed += 1
            continue

        if now - call.start_time >= ANSWER_WINDOW:
            call.checked = True
            call.is_unique = True
            session.add(call)
            processed += 1

    session.commit()
    logger.info("Unique lost check finished: %s calls", processed)
    return processed
