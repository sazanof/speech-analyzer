from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import String, cast, func, or_
from sqlmodel import Session, select

from calls_web.auth import require_moderator
from calls_web.database import get_session
from calls_web.models import Employee, Scenario, ScenarioOperation, User, VirtualNumber

router = APIRouter(prefix="/admin", tags=["directory"])


@router.get("/departments")
def list_departments(
    session: Session = Depends(get_session),
    _user: User = Depends(require_moderator),
):
    rows = session.exec(
        select(User.department)
        .where(User.department.is_not(None))
        .where(User.department != "")
        .distinct()
        .order_by(User.department)
    ).all()
    return [row for row in rows if row]


@router.post("/employees")
def list_employees(
    payload: dict,
    session: Session = Depends(get_session),
    _user: User = Depends(require_moderator),
):
    page = max(int(payload.get("page") or 1), 1)
    limit = max(int(payload.get("limit") or 25), 1)
    filters = payload.get("filters") or {}
    term = (payload.get("term") or filters.get("term") or "").strip()

    query = select(Employee)
    count_query = select(func.count(Employee.id))
    bitrix_filter = filters.get("bitrix_id")
    if isinstance(bitrix_filter, list) and len(bitrix_filter) == 2 and bitrix_filter[0] in ("!=", "="):
        users_with_bitrix = select(User.id).where(User.bitrix_id.is_not(None))
        query = query.where(Employee.user_id.in_(users_with_bitrix))
        count_query = count_query.where(Employee.user_id.in_(users_with_bitrix))
    if term:
        like = f"%{term}%"
        matching_users = select(User.id).where(
            or_(
                User.firstname.like(like),
                User.lastname.like(like),
                User.username.like(like),
            )
        )
        condition = or_(
            Employee.full_name.like(like),
            Employee.login.like(like),
            cast(Employee.extension_number, String).like(like),
            Employee.user_id.in_(matching_users),
        )
        query = query.where(condition)
        count_query = count_query.where(condition)

    total = session.exec(count_query).one()
    rows = session.exec(
        query.order_by(Employee.full_name).offset((page - 1) * limit).limit(limit)
    ).all()
    last_page = max((total + limit - 1) // limit, 1)
    return {
        "current_page": page,
        "data": [serialize_employee(session, employee) for employee in rows],
        "last_page": last_page,
        "per_page": limit,
        "total": total,
    }


def serialize_employee(session: Session, employee: Employee) -> dict:
    user = session.get(User, employee.user_id) if employee.user_id else None
    return {
        "id": employee.id,
        "user_id": employee.user_id,
        "employee_id": employee.employee_id,
        "extension_number": employee.extension_number,
        "login": employee.login,
        "first_name": employee.first_name,
        "last_name": employee.last_name,
        "full_name": employee.full_name,
        "transcribe": bool(employee.transcribe),
        "user": {
            "id": user.id,
            "firstname": user.firstname,
            "lastname": user.lastname,
            "email": user.email,
            "department": user.department,
            "position": user.position,
            "bitrix_id": user.bitrix_id,
        }
        if user
        else None,
    }


def serialize_operation(session: Session, operation: ScenarioOperation) -> dict:
    created_by = None
    responsible_by = None
    if operation.b24_created_by:
        created_by = session.exec(
            select(Employee).where(Employee.user_id == operation.b24_created_by)
        ).first()
    if operation.b24_responsible_id:
        responsible_by = session.exec(
            select(Employee).where(Employee.user_id == operation.b24_responsible_id)
        ).first()
    return {
        "id": operation.id,
        "operation_id": operation.operation_id,
        "name": operation.name,
        "b24_created_by": operation.b24_created_by,
        "b24_responsible_id": operation.b24_responsible_id,
        "created_by": serialize_employee(session, created_by) if created_by else None,
        "responsible_by": serialize_employee(session, responsible_by) if responsible_by else None,
    }


@router.get("/numbers")
def list_numbers(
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
                "virtual_number_id": number.virtual_number_id,
                "number": number.number,
                "type": number.type,
                "prefix": number.prefix,
                "status": number.status,
                "category": number.category,
                "activation_date": number.activation_date,
                "scenarios": [
                    {
                        "id": scenario.id,
                        "scenario_id": scenario.scenario_id,
                        "name": scenario.name,
                        "operations": [
                            serialize_operation(session, operation)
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


@router.post("/operations/{operation_id}")
def update_operation(
    operation_id: int,
    payload: dict,
    session: Session = Depends(get_session),
    _user: User = Depends(require_moderator),
):
    operation = session.get(ScenarioOperation, operation_id)
    if operation is None:
        raise HTTPException(status_code=404, detail="Operation not found")
    created_by = payload.get("b24_created_by")
    responsible_by = payload.get("b24_responsible_id")
    if created_by is not None:
        employee = session.get(Employee, int(created_by))
        operation.b24_created_by = employee.user_id if employee else None
    if responsible_by is not None:
        employee = session.get(Employee, int(responsible_by))
        operation.b24_responsible_id = employee.user_id if employee else None
    session.add(operation)
    session.commit()
    session.refresh(operation)
    return serialize_operation(session, operation)
