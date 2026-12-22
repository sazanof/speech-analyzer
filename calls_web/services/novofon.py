import logging
from datetime import datetime
from typing import Any, Optional

from sqlmodel import Session, select

from calls_web.models import Call, Employee, Scenario, VirtualNumber
from calls_web.services.notifications import notify_lost_call
from calls_web.services.speech import enqueue_recording

logger = logging.getLogger(__name__)


def _get(data: Any, *path: str, default=None):
    current = data
    for key in path:
        if not isinstance(current, dict) or key not in current:
            return default
        current = current[key]
    return current if current is not None else default


def parse_datetime(value: Any) -> Optional[datetime]:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value)
    text = str(value).strip()
    if text.isdigit():
        return datetime.fromtimestamp(int(text))
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%d.%m.%Y %H:%M:%S"):
            try:
                return datetime.strptime(text, fmt)
            except ValueError:
                continue
    logger.warning("Cannot parse datetime: %r", value)
    return None


def _virtual_number_id(session: Session, value: Any) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, dict):
        value = value.get("number") or value.get("virtual_phone_number") or value.get("id")
    number = session.exec(select(VirtualNumber).where(VirtualNumber.number == str(value))).first()
    if number is not None:
        return number.id
    if isinstance(value, int) or str(value).isdigit():
        number = session.exec(
            select(VirtualNumber).where(VirtualNumber.virtual_number_id == int(value))
        ).first()
        if number is not None:
            return number.id
    return None


def _scenario_id(session: Session, value: Any) -> Optional[int]:
    if value is None:
        return None
    scenario = session.exec(select(Scenario).where(Scenario.scenario_id == int(value))).first()
    return scenario.id if scenario else None


def _employee_id(session: Session, value: Any) -> Optional[int]:
    if value is None:
        return None
    employee = session.exec(select(Employee).where(Employee.employee_id == int(value))).first()
    return employee.id if employee else None


def _apply_common(call: Call, session: Session, payload: dict) -> None:
    direction = _get(payload, "direction") or _get(payload, "contact_info", "direction")
    if direction:
        call.direction = str(direction)
    if "is_internal" in payload:
        call.is_internal = bool(payload["is_internal"])

    vn = _virtual_number_id(session, payload.get("virtual_phone_number"))
    if vn is not None:
        call.virtual_phone_number_id = vn

    scenario_id = _scenario_id(session, payload.get("scenario_id"))
    if scenario_id is not None:
        call.scenario_id = scenario_id

    phone = _get(payload, "contact_info", "contact_phone_number")
    if phone:
        call.contact_phone_number = str(phone)


def _get_or_create_call(session: Session, payload: dict) -> Optional[Call]:
    raw_id = payload.get("call_session_id") or _get(payload, "call_session_id")
    if raw_id is None:
        return None
    try:
        call_session_id = int(raw_id)
    except (TypeError, ValueError):
        return None

    call = session.exec(select(Call).where(Call.call_session_id == call_session_id)).first()
    if call is None:
        call = Call(
            call_session_id=call_session_id,
            direction=str(payload.get("direction") or "in"),
            contact_phone_number=str(_get(payload, "contact_info", "contact_phone_number") or ""),
            start_time=parse_datetime(payload.get("start_time")) or parse_datetime(payload.get("notification_time")) or datetime.now(),
        )
        session.add(call)
        session.flush()
    return call


def handle_event(session: Session, event_type: str, payload: dict) -> Optional[Call]:
    call = _get_or_create_call(session, payload)
    if call is None:
        logger.warning("Novofon %s without call_session_id: %r", event_type, payload)
        return None

    _apply_common(call, session, payload)

    if event_type in ("incoming", "outgoing"):
        call.start_time = parse_datetime(payload.get("start_time")) or call.start_time
        employee_id = _employee_id(session, _get(payload, "employee_info", "employee_id"))
        if employee_id is not None:
            call.employee_id = employee_id

    elif event_type == "start":
        call.answer_time = parse_datetime(payload.get("answer_time")) or call.answer_time
        employee_id = _employee_id(session, _get(payload, "employee_info", "employee_id"))
        if employee_id is not None:
            call.employee_id = employee_id

    elif event_type in ("end", "finish"):
        call_info = payload.get("call_info") or {}
        for source, target in (
            ("call_status", "call_status"),
            ("call_source", "call_source"),
            ("talk_time_duration", "talk_time_duration"),
            ("total_time_duration", "total_time_duration"),
            ("wait_time_duration", "wait_time_duration"),
        ):
            value = call_info.get(source)
            if value is not None:
                setattr(call, target, value)

        finish_time = parse_datetime(payload.get("finish_time"))
        if finish_time:
            call.finish_time = finish_time
        if payload.get("finish_reason") is not None:
            call.finish_reason = payload.get("finish_reason")
        if payload.get("last_scenario_operation_id") is not None:
            call.last_scenario_operation_id = payload.get("last_scenario_operation_id")
        if payload.get("last_scenario_operation_name") is not None:
            call.last_scenario_operation_name = payload.get("last_scenario_operation_name")
        employee_id = _employee_id(session, _get(payload, "employee_info", "employee_id"))
        if employee_id is not None:
            call.employee_id = employee_id

        if call.call_status == "lost" and call.direction == "in":
            notify_lost_call(session, call)

    elif event_type == "lost":
        call_info = payload.get("call_info") or {}
        if call_info.get("wait_time_duration") is not None:
            call.wait_time_duration = call_info["wait_time_duration"]
        if call_info.get("call_status") is not None:
            call.call_status = call_info["call_status"]
        if payload.get("group_ids") is not None:
            call.group_ids = payload.get("group_ids")
        if payload.get("employee_ids") is not None:
            call.employee_ids = payload.get("employee_ids")

    elif event_type == "record":
        record_info = payload.get("call_record_file_info") or {}
        if record_info.get("file_link") is not None:
            call.call_record_file = record_info.get("file_link")
        if record_info.get("call_record_duration") is not None:
            call.call_record_duration = int(record_info["call_record_duration"])
        enqueue_recording(session, call)

    session.add(call)
    session.flush()
    return call
