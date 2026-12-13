from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from calls_web.api.directory import serialize_employee
from calls_web.auth import require_moderator
from calls_web.database import get_session
from calls_web.models import Employee, Scenario, ScenarioOperation, Search, User, VirtualNumber

router = APIRouter(prefix="/admin/search", tags=["searches"])


def serialize_search(session: Session, search: Search) -> dict:
    employees = session.exec(select(Employee).where(Employee.id.in_(search.employees or []))).all()
    numbers = session.exec(
        select(VirtualNumber).where(VirtualNumber.id.in_(search.numbers or []))
    ).all()
    scenarios = session.exec(
        select(Scenario).where(Scenario.id.in_(search.scenarios or []))
    ).all()
    operations = session.exec(
        select(ScenarioOperation).where(ScenarioOperation.operation_id.in_(search.operations or []))
    ).all()
    return {
        "id": search.id,
        "user_id": search.user_id,
        "name": search.name,
        "description": search.description,
        "employees": search.employees or [],
        "departments": search.departments or [],
        "numbers": search.numbers or [],
        "scenarios": search.scenarios or [],
        "operations": search.operations or [],
        "options": search.options,
        "direction": search.direction,
        "is_internal": search.is_internal,
        "call_status": search.call_status,
        "only_recorded": search.only_recorded,
        "notifications": bool(search.notifications),
        "created_at": search.created_at,
        "updated_at": search.updated_at,
        "selectedEmployees": [serialize_employee(session, employee) for employee in employees],
        "selectedNumbers": [
            {"id": number.id, "number": number.number} for number in numbers
        ],
        "selectedScenarios": [{"id": item.id, "name": item.name} for item in scenarios],
        "selectedOperations": [{"id": item.id, "name": item.name} for item in operations],
    }


def _payload_to_fields(payload: dict) -> dict:
    allowed = {
        "name",
        "description",
        "employees",
        "departments",
        "numbers",
        "scenarios",
        "operations",
        "options",
        "direction",
        "is_internal",
        "call_status",
        "only_recorded",
        "notifications",
    }
    return {key: value for key, value in payload.items() if key in allowed}


@router.get("")
def list_searches(
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    searches = session.exec(select(Search).where(Search.user_id == user.id)).all()
    return [serialize_search(session, search) for search in searches]


@router.get("/config")
def get_config(
    session: Session = Depends(get_session),
    _user: User = Depends(require_moderator),
):
    numbers = session.exec(select(VirtualNumber)).all()
    result = []
    for number in numbers:
        scenarios = session.exec(select(Scenario).where(Scenario.virtual_number_id == number.id)).all()
        result.append(
            {
                "id": number.id,
                "number": number.number,
                "virtual_number_id": number.virtual_number_id,
                "type": number.type,
                "prefix": number.prefix,
                "status": number.status,
                "category": number.category,
                "scenarios": [
                    {
                        "id": scenario.id,
                        "scenario_id": scenario.scenario_id,
                        "name": scenario.name,
                        "operations": [
                            {"id": operation.id, "operation_id": operation.operation_id, "name": operation.name}
                            for operation in session.exec(
                                select(ScenarioOperation).where(
                                    ScenarioOperation.scenario_id == scenario.id
                                )
                            ).all()
                        ],
                    }
                    for scenario in scenarios
                ],
            }
        )
    return result


@router.post("")
def create_search(
    payload: dict,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    fields = _payload_to_fields(payload)
    if not fields.get("name"):
        raise HTTPException(status_code=422, detail="name is required")
    search = Search(user_id=user.id, **fields)
    session.add(search)
    session.commit()
    session.refresh(search)
    return serialize_search(session, search)


@router.get("/{search_id}")
def get_search(
    search_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    search = session.exec(
        select(Search).where(Search.id == search_id, Search.user_id == user.id)
    ).first()
    if search is None:
        raise HTTPException(status_code=404, detail="Search model not found")
    return serialize_search(session, search)


@router.put("/{search_id}")
def update_search(
    search_id: int,
    payload: dict,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    search = session.exec(
        select(Search).where(Search.id == search_id, Search.user_id == user.id)
    ).first()
    if search is None:
        raise HTTPException(status_code=404, detail="Search model not found")
    for key, value in _payload_to_fields(payload).items():
        setattr(search, key, value)
    session.add(search)
    session.commit()
    session.refresh(search)
    return serialize_search(session, search)


@router.delete("/{search_id}")
def delete_search(
    search_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    search = session.exec(
        select(Search).where(Search.id == search_id, Search.user_id == user.id)
    ).first()
    if search is None:
        raise HTTPException(status_code=404, detail="Search model not found")
    session.delete(search)
    session.commit()
    return True
