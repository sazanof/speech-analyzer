import logging
from datetime import datetime, timedelta

from sqlmodel import Session, select

from calls_web.models import Call, Employee

logger = logging.getLogger(__name__)


def check_unique_lost(session: Session) -> int:
    """Port of App\\Console\\Commands\\CheckUniqueLostCalls."""
    calls = session.exec(
        select(Call).where(
            Call.call_status == "lost",
            Call.direction == "in",
            Call.checked.is_(False),
            Call.employee_ids.is_not(None),
        )
    ).all()

    processed = 0
    for call in calls:
        if call.related_call_id is not None or not call.start_time:
            continue

        employee_ids = [int(value) for value in (call.employee_ids or [])]
        employees = session.exec(
            select(Employee).where(Employee.employee_id.in_(employee_ids))
        ).all()
        employee_db_ids = [employee.id for employee in employees]
        window_end = call.start_time + timedelta(days=1)

        answered = session.exec(
            select(Call)
            .where(
                Call.call_status != "lost",
                Call.direction == "in",
                Call.contact_phone_number == call.contact_phone_number,
                Call.start_time >= call.start_time,
                Call.start_time <= window_end,
            )
            .order_by(Call.start_time)
        ).first()
        if answered is not None:
            answered.related_call_id = call.id
            call.checked = True
            session.add(answered)
            session.add(call)
            processed += 1
            continue

        callback = session.exec(
            select(Call)
            .where(
                Call.direction == "out",
                Call.contact_phone_number == call.contact_phone_number,
                Call.employee_id.in_(employee_db_ids),
                Call.start_time >= call.start_time,
                Call.start_time <= window_end,
            )
            .order_by(Call.start_time)
        ).first()
        if callback is not None:
            callback.related_call_id = call.id
            call.checked = True
            session.add(callback)
            session.add(call)
            processed += 1
            continue

        if datetime.now() - call.start_time >= timedelta(hours=24):
            call.checked = True
            call.is_unique = True
            session.add(call)
            processed += 1

    session.commit()
    logger.info("Unique lost check finished: %s calls", processed)
    return processed
