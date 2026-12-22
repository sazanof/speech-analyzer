from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, or_
from sqlmodel import Session, select

from calls_web.auth import require_admin
from calls_web.database import get_session
from calls_web.models import User
from calls_web.scheduler import get_job, run_job
from calls_web.services import ldap
from calls_web.settings import settings

router = APIRouter(prefix="/admin/users", tags=["users"])

SYNC_JOB_KEY = "ldap.sync_users"


class UserRoles(BaseModel):
    is_moderator: bool | None = None
    is_admin: bool | None = None


def serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "firstname": user.firstname,
        "lastname": user.lastname,
        "department": user.department,
        "position": user.position,
        "phone": user.phone,
        "organization": user.organization,
        "bitrix_id": user.bitrix_id,
        "is_moderator": bool(user.is_moderator),
        "is_admin": bool(user.is_admin),
        "is_local_admin": user.username == settings.LOCAL_ADMIN_USER,
        "deleted": user.deleted_at is not None,
        "deleted_at": user.deleted_at.isoformat() if user.deleted_at else None,
        "updated_at": user.updated_at.isoformat() if user.updated_at else None,
    }


def _is_protected(user: User, current: User) -> bool:
    """Локального admin и себя менять нельзя — защита от потери доступа."""
    return user.username == settings.LOCAL_ADMIN_USER or user.id == current.id


@router.get("")
def list_users(
    page: int = 1,
    limit: int = 25,
    term: str | None = None,
    role: str | None = None,
    include_deleted: bool = False,
    session: Session = Depends(get_session),
    _user: User = Depends(require_admin),
):
    page = max(int(page or 1), 1)
    limit = min(max(int(limit or 25), 1), 200)

    conditions = []
    if not include_deleted:
        conditions.append(User.deleted_at.is_(None))
    if term and term.strip():
        like = f"%{term.strip()}%"
        conditions.append(
            or_(
                User.username.like(like),
                User.email.like(like),
                User.firstname.like(like),
                User.lastname.like(like),
                User.department.like(like),
                User.position.like(like),
            )
        )
    if role == "admin":
        conditions.append(User.is_admin.is_(True))
    elif role == "moderator":
        conditions.append(User.is_moderator.is_(True))
        conditions.append(User.is_admin.is_(False))
    elif role == "user":
        conditions.append(User.is_moderator.is_(False))
        conditions.append(User.is_admin.is_(False))

    query = select(User)
    count_query = select(func.count(User.id))
    for condition in conditions:
        query = query.where(condition)
        count_query = count_query.where(condition)

    total = session.exec(count_query).one()
    rows = session.exec(
        query.order_by(User.lastname, User.firstname, User.username)
        .offset((page - 1) * limit)
        .limit(limit)
    ).all()
    return {
        "current_page": page,
        "data": [serialize_user(user) for user in rows],
        "last_page": max((total + limit - 1) // limit, 1),
        "per_page": limit,
        "total": total,
    }


@router.get("/sync")
def sync_status(_user: User = Depends(require_admin)):
    try:
        state = get_job(SYNC_JOB_KEY)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Задание не найдено") from exc
    state["configured"] = ldap.is_configured()
    return state


@router.post("/sync")
def sync_now(user: User = Depends(require_admin)):
    if not ldap.is_configured():
        raise HTTPException(status_code=400, detail="LDAP не настроен")
    try:
        run_id = run_job(SYNC_JOB_KEY, user_id=user.id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Задание не найдено") from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=403, detail="Ручной запуск задания отключён"
        ) from exc
    if run_id is None:
        raise HTTPException(status_code=409, detail="Синхронизация LDAP уже выполняется")
    return {"success": True, "run_id": run_id}


@router.patch("/{user_id}")
def update_user_roles(
    user_id: int,
    payload: UserRoles,
    session: Session = Depends(get_session),
    current: User = Depends(require_admin),
):
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    if _is_protected(user, current):
        raise HTTPException(
            status_code=422,
            detail="Нельзя менять свои роли или роли локального администратора",
        )
    if user.deleted_at is not None:
        raise HTTPException(
            status_code=422,
            detail="Восстановите пользователя перед изменением ролей",
        )
    if payload.is_moderator is not None:
        user.is_moderator = bool(payload.is_moderator)
    if payload.is_admin is not None:
        user.is_admin = bool(payload.is_admin)
    user.updated_at = datetime.now()
    session.add(user)
    session.commit()
    session.refresh(user)
    return serialize_user(user)


@router.post("/{user_id}/restore")
def restore_user(
    user_id: int,
    session: Session = Depends(get_session),
    _user: User = Depends(require_admin),
):
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    user.deleted_at = None
    user.updated_at = datetime.now()
    session.add(user)
    session.commit()
    session.refresh(user)
    return serialize_user(user)
