import logging
import time
from datetime import datetime
from typing import Any, Optional

import httpx
from sqlmodel import Session, select

from calls_web.models import (
    Employee,
    EmployeeGroup,
    Group,
    Scenario,
    ScenarioOperation,
    Status,
    User,
    VirtualNumber,
)
from calls_web.settings import settings

logger = logging.getLogger(__name__)


class NovofonApiError(RuntimeError):
    pass


class NovofonAPI:
    def __init__(self):
        self.url = settings.NOVOFON_API_URL
        self.token = settings.NOVOFON_API_KEY
        self.app_id = settings.NOVOFON_API_APP_ID

    def call(self, method: str, params: Optional[dict] = None) -> list[dict]:
        if not self.token:
            raise NovofonApiError("NOVOFON_API_KEY is not configured")
        payload = {
            "jsonrpc": "2.0",
            "id": int(time.time()),
            "method": method,
            "params": {"access_token": self.token, **(params or {})},
        }
        try:
            with httpx.Client(timeout=30) as client:
                response = client.post(self.url, json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPError as exc:
            raise NovofonApiError(f"{method} failed: {exc}") from exc

        if "error" in data:
            raise NovofonApiError(f"{method} failed: {data['error']}")
        result = data.get("result") or {}
        value = result.get("data") or []
        return value if isinstance(value, list) else []

    def scenarios(self) -> list[dict]:
        return self.call(
            "get.scenarios",
            {"fields": ["id", "name", "sites", "operations", "virtual_phone_numbers", "campaigns"]},
        )

    def virtual_numbers(self) -> list[dict]:
        return self.call("get.virtual_numbers")

    def statuses(self) -> list[dict]:
        return self.call("get.statuses")

    def employees(self) -> list[dict]:
        return self.call("get.employees")

    def groups(self) -> list[dict]:
        return self.call("get.group_employees")


def _pick(data: dict, *names, default=None):
    for name in names:
        if name in data and data[name] is not None:
            return data[name]
    return default


def _as_bool(value: Any) -> Optional[bool]:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "on", "enabled"):
        return True
    if text in ("0", "false", "no", "off", "disabled", ""):
        return False
    return bool(value)


def _dt(value: Any) -> Optional[datetime]:
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    text = str(value)
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def sync_all(session: Session) -> dict:
    api = NovofonAPI()
    counters = {"scenarios": 0, "operations": 0, "numbers": 0, "statuses": 0, "employees": 0, "groups": 0}

    scenarios = api.scenarios()
    for item in scenarios:
        scenario = session.exec(
            select(Scenario).where(Scenario.scenario_id == int(_pick(item, "id", "scenario_id")))
        ).first()
        if scenario is None:
            scenario = Scenario(scenario_id=int(_pick(item, "id", "scenario_id")))
        scenario.name = _pick(item, "name", "scenario_name", default=scenario.name)
        session.add(scenario)
        session.flush()
        counters["scenarios"] += 1

        current_ids = []
        for operation in _pick(item, "operations", default=[]) or []:
            operation_id = int(_pick(operation, "id", "operation_id"))
            db_operation = session.exec(
                select(ScenarioOperation).where(ScenarioOperation.operation_id == operation_id)
            ).first()
            if db_operation is None:
                db_operation = ScenarioOperation(operation_id=operation_id)
            db_operation.scenario_id = scenario.id
            db_operation.name = _pick(operation, "name", default=db_operation.name)
            session.add(db_operation)
            session.flush()
            current_ids.append(db_operation.id)
            counters["operations"] += 1

        for operation in session.exec(
            select(ScenarioOperation).where(ScenarioOperation.scenario_id == scenario.id)
        ).all():
            if operation.id not in current_ids:
                session.delete(operation)

    for item in api.virtual_numbers():
        number_id = int(_pick(item, "id", "virtual_number_id"))
        number = session.exec(
            select(VirtualNumber).where(VirtualNumber.virtual_number_id == number_id)
        ).first()
        if number is None:
            number = VirtualNumber(virtual_number_id=number_id)
        number.number = str(_pick(item, "virtual_phone_number", "virtualPhoneNumber", "number", default=number.number or ""))
        number.type = _pick(item, "type", default=number.type)
        number.prefix = _pick(item, "prefix", default=number.prefix)
        number.status = _pick(item, "status", default=number.status)
        number.category = _pick(item, "category", default=number.category)
        number.activation_date = _dt(_pick(item, "activation_date", "activationDate", default=number.activation_date))
        session.add(number)
        session.flush()
        counters["numbers"] += 1

        for scenario_item in _pick(item, "scenarios", default=[]) or []:
            scenario_id = int(_pick(scenario_item, "scenario_id", "scenarioId", "id"))
            scenario = session.exec(
                select(Scenario).where(Scenario.scenario_id == scenario_id)
            ).first()
            if scenario is not None:
                scenario.virtual_number_id = number.id
                session.add(scenario)

    for item in api.statuses():
        status_id = int(_pick(item, "id", "status_id"))
        status = session.exec(select(Status).where(Status.status_id == status_id)).first()
        if status is None:
            status = Status(status_id=status_id)
        status.name = _pick(item, "name", default=status.name)
        status.description = _pick(item, "description", default=status.description)
        status.color = _pick(item, "color", default=status.color)
        status.priority = _pick(item, "priority", default=status.priority)
        status.mnemonic = _pick(item, "mnemonic", default=status.mnemonic)
        status.is_deleted = bool(_as_bool(_pick(item, "is_deleted", default=status.is_deleted)))
        status.allowed_phone_protocols = _pick(item, "allowed_phone_protocols", default=status.allowed_phone_protocols)
        session.add(status)
        counters["statuses"] += 1

    for item in api.employees():
        employee_id = int(_pick(item, "id", "employee_id"))
        employee = session.exec(select(Employee).where(Employee.employee_id == employee_id)).first()
        if employee is None:
            employee = Employee(employee_id=employee_id)
        full_name = _pick(item, "full_name", "fullName", default=employee.full_name)
        user = session.exec(select(User).where(User.username == full_name)).first() if full_name else None
        employee.user_id = user.id if user else employee.user_id
        employee.login = _pick(item, "login", default=employee.login)
        employee.first_name = _pick(item, "first_name", "firstName", default=employee.first_name)
        employee.last_name = _pick(item, "last_name", "lastName", default=employee.last_name)
        employee.full_name = full_name
        employee.status_id = _pick(item, "status_id", "statusId", default=employee.status_id)
        employee.status = _pick(item, "status", default=employee.status)
        employee.calls_available = bool(
            _as_bool(_pick(item, "calls_available", "callsAvailable", default=employee.calls_available))
        )
        employee.calls_recording = _as_bool(
            _pick(item, "call_recording", "callRecording", default=employee.calls_recording)
        )
        extension = _pick(item, "extension", default={}) or {}
        employee.extension_number = _pick(
            extension, "extension_phone_number", "extensionPhoneNumber", default=employee.extension_number
        )
        employee.allowed_call_types = _pick(item, "allowed_in_call_types", "allowedInCallTypes", default=employee.allowed_call_types)
        employee.in_external_allowed_directions = _pick(item, "in_external_allowed_call_directions", "inExternalAllowedCallDirections", default=employee.in_external_allowed_directions)
        employee.in_internal_allowed_directions = _pick(item, "in_internal_allowed_call_directions", "inInternalAllowedCallDirections", default=employee.in_internal_allowed_directions)
        employee.allowed_out_call_types = _pick(item, "allowed_out_call_types", "allowedOutCallTypes", default=employee.allowed_out_call_types)
        employee.out_external_allowed_directions = _pick(item, "out_external_allowed_call_directions", "outExternalAllowedCallDirections", default=employee.out_external_allowed_directions)
        employee.out_internal_allowed_directions = _pick(item, "out_internal_allowed_call_directions", "outInternalAllowedCallDirections", default=employee.out_internal_allowed_directions)
        session.add(employee)
        counters["employees"] += 1

    for item in api.groups():
        group_id = int(_pick(item, "id", "group_id"))
        group = session.exec(select(Group).where(Group.group_id == group_id)).first()
        if group is None:
            group = Group(group_id=group_id)
        group.name = _pick(item, "name", default=group.name)
        session.add(group)
        session.flush()
        counters["groups"] += 1

        member_employee_ids = []
        for member in _pick(item, "members", default=[]) or []:
            employee_id = int(_pick(member, "employee_id", "employeeId", "id"))
            employee = session.exec(
                select(Employee).where(Employee.employee_id == employee_id)
            ).first()
            if employee is None:
                continue
            member_employee_ids.append(employee.id)
            exists = session.exec(
                select(EmployeeGroup).where(
                    EmployeeGroup.employee_id == employee.id,
                    EmployeeGroup.group_id == group.id,
                )
            ).first()
            if exists is None:
                session.add(EmployeeGroup(employee_id=employee.id, group_id=group.id))

        for link in session.exec(
            select(EmployeeGroup).where(EmployeeGroup.group_id == group.id)
        ).all():
            if link.employee_id not in member_employee_ids:
                session.delete(link)

    session.commit()
    logger.info("Novofon sync finished: %s", counters)
    return counters
