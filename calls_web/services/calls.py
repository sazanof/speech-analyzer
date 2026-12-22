from datetime import datetime, time
from typing import Any, Optional

from sqlalchemy import or_
from sqlmodel import Session, select

from calls_web.models import (
    Call,
    Employee,
    Scenario,
    ScenarioOperation,
    Search,
    User,
    VirtualNumber,
)
from calls_web.services.speech import attach_speech_statuses


def parse_date(value: Any, end_of_day: bool = False) -> Optional[datetime]:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).strip()
    for fmt in ("%d.%m.%Y", "%Y-%m-%d"):
        try:
            parsed = datetime.strptime(text, fmt)
            return datetime.combine(parsed.date(), time.max if end_of_day else time.min)
        except ValueError:
            continue
    return None


def fmt_dt(value: Optional[datetime]) -> Optional[str]:
    return value.strftime("%d.%m.%Y %H:%M:%S") if value else None


def _operation_for_call(session: Session, call: Call) -> Optional[ScenarioOperation]:
    if call.last_scenario_operation_id is None:
        return None
    return session.exec(
        select(ScenarioOperation).where(
            ScenarioOperation.operation_id == call.last_scenario_operation_id
        )
    ).first()


def serialize_call(session: Session, call: Call, include_related: bool = True) -> dict:
    employee = session.get(Employee, call.employee_id) if call.employee_id else None
    employee_user = session.get(User, employee.user_id) if employee and employee.user_id else None
    virtual_number = (
        session.get(VirtualNumber, call.virtual_phone_number_id)
        if call.virtual_phone_number_id
        else None
    )
    scenario = session.get(Scenario, call.scenario_id) if call.scenario_id else None
    operation = _operation_for_call(session, call)

    data = {
        "id": call.id,
        "call_session_id": call.call_session_id,
        "scenario_id": call.scenario_id,
        "virtual_phone_number_id": call.virtual_phone_number_id,
        "direction": call.direction,
        "employee_id": call.employee_id,
        "is_internal": bool(call.is_internal),
        "call_source": call.call_source,
        "call_status": call.call_status,
        "extension_phone_number": call.extension_phone_number,
        "contact_phone_number": call.contact_phone_number,
        "start_time": fmt_dt(call.start_time),
        "answer_time": fmt_dt(call.answer_time),
        "finish_time": fmt_dt(call.finish_time),
        "finish_reason": call.finish_reason,
        "talk_time_duration": call.talk_time_duration,
        "total_time_duration": call.total_time_duration,
        "wait_time_duration": call.wait_time_duration,
        "call_record_file": call.call_record_file,
        "call_record_duration": call.call_record_duration,
        "last_scenario_operation_id": call.last_scenario_operation_id,
        "last_scenario_operation_name": call.last_scenario_operation_name,
        "unique": bool(call.is_unique),
        "related_call_id": call.related_call_id,
        "group_ids": call.group_ids,
        "employee_ids": call.employee_ids,
        "checked": bool(call.checked),
        "speech_id": call.speech_id,
        "tags": call.tags,
        "analyze_finished": bool(call.analyze_finished),
        "operator_problem_score": call.operator_problem_score,
        "client_problem_score": call.client_problem_score,
        "is_problem": bool(call.is_problem),
        "conversation": call.conversation,
        "comment": call.comment,
        "created_at": fmt_dt(call.created_at),
        "updated_at": fmt_dt(call.updated_at),
        "employee": {
            "id": employee.id,
            "user_id": employee.user_id,
            "employee_id": employee.employee_id,
            "extension_number": employee.extension_number,
            "full_name": employee.full_name,
            "login": employee.login,
            "user": {
                "id": employee_user.id,
                "firstname": employee_user.firstname,
                "lastname": employee_user.lastname,
                "email": employee_user.email,
                "department": employee_user.department,
                "position": employee_user.position,
            }
            if employee_user
            else None,
        }
        if employee
        else None,
        "virtual_number": {"id": virtual_number.id, "number": virtual_number.number}
        if virtual_number
        else None,
        "scenario": {"id": scenario.id, "scenario_id": scenario.scenario_id, "name": scenario.name}
        if scenario
        else None,
        "operation": {"id": operation.id, "name": operation.name} if operation else None,
    }
    if include_related:
        related = session.exec(select(Call).where(Call.related_call_id == call.id)).all()
        data["related"] = [serialize_call(session, item, include_related=False) for item in related]
        data["related_count"] = len(related)
    return data


def get_search(session: Session, user: User, search_id: Any) -> Search:
    try:
        search_id = int(search_id)
    except (TypeError, ValueError):
        raise ValueError("active_search_id is required")
    search = session.exec(
        select(Search).where(Search.id == search_id, Search.user_id == user.id)
    ).first()
    if search is None:
        raise LookupError("Search model not found")
    return search


def build_call_conditions(session: Session, search: Search, payload: dict | None = None) -> list:
    """Условия выборки звонков по поисковой модели и переопределениям фильтра.

    Используется и списком звонков, и отчётами, и аналитическими виджетами,
    чтобы все разделы трактовали поисковую модель одинаково.
    """
    payload = payload or {}
    conditions = [Call.related_call_id.is_(None)]

    # Every scope is optional: a search can contain only employees, only a
    # number, only a department, or any combination of them.
    direction = payload.get("direction") or search.direction
    if direction:
        conditions.append(Call.direction == direction)

    status = payload.get("status") or search.call_status
    if status:
        conditions.append(Call.call_status == status)

    is_internal = payload.get("is_internal", search.is_internal)
    if is_internal is not None:
        conditions.append(Call.is_internal.is_(bool(is_internal)))

    contacts = payload.get("contacts") or []
    if contacts:
        conditions.append(Call.contact_phone_number.in_(contacts))

    employee_ids = payload.get("employees_ids") or search.employees or []
    employee_ids = [int(item) for item in employee_ids if str(item).isdigit()]
    if employee_ids:
        conditions.append(Call.employee_id.in_(employee_ids))

    departments = [item for item in (search.departments or []) if item]
    if departments:
        department_employee_ids = select(Employee.id).where(
            Employee.user_id.in_(
                select(User.id).where(User.department.in_(departments))
            )
        )
        conditions.append(Call.employee_id.in_(department_employee_ids))

    numbers = [int(item) for item in (search.numbers or [])]
    if numbers:
        conditions.append(Call.virtual_phone_number_id.in_(numbers))

    scenarios = [int(item) for item in (search.scenarios or [])]
    if scenarios:
        conditions.append(Call.scenario_id.in_(scenarios))

    operation_ids = payload.get("operation") or []
    mapped_operation_ids: list[int] = []
    if operation_ids:
        selected_operations = session.exec(
            select(ScenarioOperation).where(ScenarioOperation.id.in_([int(x) for x in operation_ids]))
        ).all()
        mapped_operation_ids = [item.operation_id for item in selected_operations]
    if not mapped_operation_ids:
        mapped_operation_ids = [int(item) for item in (search.operations or [])]
    if mapped_operation_ids:
        conditions.append(Call.last_scenario_operation_id.in_(mapped_operation_ids))

    reasons = payload.get("reason") or []
    if reasons:
        conditions.append(Call.finish_reason.in_(reasons))

    comment = payload.get("comment")
    if comment:
        conditions.append(Call.comment.like(f"%{comment}%"))

    record = payload.get("record")
    if record == 1 or (search.only_recorded and record != 0):
        conditions.append(Call.call_record_file.is_not(None))
    elif record == 0:
        conditions.append(Call.call_record_file.is_(None))

    range_value = payload.get("range") or []
    if len(range_value) == 2:
        start = parse_date(range_value[0])
        end = parse_date(range_value[1], end_of_day=True)
        if start:
            conditions.append(Call.start_time >= start)
        if end:
            conditions.append(Call.start_time <= end)

    duration = payload.get("duration") or []
    if len(duration) == 2:
        min_minutes, max_minutes = int(duration[0]), int(duration[1])
        duration_filter = Call.total_time_duration.between(min_minutes * 60, max_minutes * 60)
        if min_minutes == 0:
            duration_filter = or_(duration_filter, Call.total_time_duration.is_(None))
        conditions.append(duration_filter)

    return conditions


def _build_query(session: Session, search: Search, payload: dict):
    conditions = build_call_conditions(session, search, payload)
    return select(Call).where(*conditions).order_by(Call.start_time.desc())


def get_calls(session: Session, user: User, payload: dict) -> tuple[list[Call], Search, int]:
    search = get_search(session, user, payload.get("active_search_id"))
    query = _build_query(session, search, payload)
    calls = list(session.exec(query).all())

    tags = payload.get("tags") or []
    if tags:
        wanted = {int(tag) for tag in tags if str(tag).isdigit()}
        calls = [
            call
            for call in calls
            if wanted.intersection(
                {int(tag.get("dictionary_id")) for tag in (call.tags or []) if tag.get("dictionary_id") is not None}
            )
        ]

    total = len(calls)
    page = max(int(payload.get("page") or 1), 1)
    limit = max(int(payload.get("limit") or 25), 1)
    start = (page - 1) * limit
    return calls[start : start + limit], search, total


def paginated_calls(session: Session, user: User, payload: dict) -> dict:
    page = max(int(payload.get("page") or 1), 1)
    limit = max(int(payload.get("limit") or 25), 1)
    calls, _search, total = get_calls(session, user, payload)
    data = [serialize_call(session, call) for call in calls]
    attach_speech_statuses(data)
    last_page = max((total + limit - 1) // limit, 1)
    return {
        "current_page": page,
        "data": data,
        "first_page_url": None,
        "from": (page - 1) * limit + 1 if total else None,
        "last_page": last_page,
        "last_page_url": None,
        "links": [],
        "next_page_url": None,
        "path": "/admin/calls",
        "per_page": limit,
        "prev_page_url": None,
        "to": min(page * limit, total) if total else None,
        "total": total,
    }


def chart_data(session: Session, user: User, payload: dict) -> dict:
    # Charts need the full filtered set, not a paginated page.
    search = get_search(session, user, payload.get("active_search_id"))
    calls = list(session.exec(_build_query(session, search, payload)).all())

    group_by = payload.get("type") or "call_status"
    interval = int(payload.get("interval") or 60)
    range_value = payload.get("range") or []
    start = parse_date(range_value[0]) if len(range_value) == 2 else None
    end = parse_date(range_value[1], end_of_day=True) if len(range_value) == 2 else None

    def group_value(call: Call):
        if group_by == "employee_id":
            return call.employee_id
        if group_by == "finish_reason":
            return call.finish_reason
        if group_by == "last_scenario_operation_id":
            return call.last_scenario_operation_id
        return call.call_status

    groups: dict[Any, dict[datetime, int]] = {}
    for call in calls:
        key = group_value(call)
        if key is None:
            continue
        bucket = call.start_time
        if interval < 1440:
            minutes = (bucket.hour * 60 + bucket.minute) // interval * interval
            bucket = bucket.replace(hour=minutes // 60, minute=minutes % 60, second=0, microsecond=0)
        else:
            bucket = bucket.replace(hour=0, minute=0, second=0, microsecond=0)
        groups.setdefault(key, {}).setdefault(bucket, 0)
        groups[key][bucket] += 1

    all_buckets = sorted({bucket for values in groups.values() for bucket in values})
    series = []
    for key, values in groups.items():
        label = str(key)
        if group_by == "employee_id":
            employee = session.get(Employee, key)
            label = employee.full_name if employee else str(key)
        elif group_by == "last_scenario_operation_id":
            operation = session.exec(
                select(ScenarioOperation).where(ScenarioOperation.operation_id == key)
            ).first()
            label = operation.name if operation else str(key)
        series.append(
            {
                "name": label,
                "type": "bar" if payload.get("chartType") == "bar" else "line",
                "stack": "total" if payload.get("stacked") else None,
                "data": [[bucket.strftime("%Y-%m-%d %H:%M:%S"), values.get(bucket, 0)] for bucket in all_buckets],
            }
        )

    return {
        "series": series,
        "xAxis": {
            "type": "category",
            "data": [bucket.strftime("%Y-%m-%d %H:%M:%S") for bucket in all_buckets],
        },
        "yAxis": {"type": "value", "minInterval": 1},
        "tooltip": {"trigger": "axis"},
        "legend": {"type": "scroll"},
        # Legacy Chart.js-ish shape kept for older clients.
        "datasets": [],
        "scales": {
            "x": {"min": start.isoformat() if start else None, "max": end.isoformat() if end else None},
            "y": {"beginAtZero": True},
        },
    }
