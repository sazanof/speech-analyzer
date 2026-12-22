import logging
import secrets

from fastapi import Depends, HTTPException, Request, status
from sqlmodel import Session, select

from calls_web.database import get_session
from calls_web.models import User
from calls_web.services import ldap
from calls_web.settings import settings

logger = logging.getLogger(__name__)


def _local_credentials_ok(username: str, password: str) -> bool:
    valid_user = secrets.compare_digest(username, settings.LOCAL_ADMIN_USER)
    valid_password = secrets.compare_digest(password, settings.LOCAL_ADMIN_PASSWORD)
    return valid_user and valid_password


def _local_admin_user(session: Session) -> User:
    """Локальный супер-админ: существует всегда и не зависит от LDAP."""
    user = session.exec(
        select(User).where(User.username == settings.LOCAL_ADMIN_USER)
    ).first()
    if user is None:
        user = User(username=settings.LOCAL_ADMIN_USER)
        session.add(user)
    user.email = user.email or "admin@localhost"
    user.firstname = user.firstname or "Local"
    user.lastname = user.lastname or "Admin"
    user.is_moderator = True
    user.is_admin = True
    user.deleted_at = None
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def _ldap_login(session: Session, username: str, password: str) -> User:
    try:
        entry = ldap.authenticate(username, password)
    except ldap.LdapError as exc:
        logger.warning("LDAP login failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="LDAP недоступен",
        ) from exc
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный логин или пароль",
        )
    user, _state = ldap.upsert_user(session, entry)
    session.commit()
    session.refresh(user)
    return user


def authenticate(
    session: Session, username: str, password: str, auth_mode: str = "auto"
) -> User:
    """Локальный admin — всегда, остальные — по выбранному способу входа.

    ``auth_mode``: ``auto`` (по умолчанию) — локальный admin, затем LDAP согласно
    ``CALLS_AUTH_MODE``; ``local`` — только локальный admin; ``ldap`` — только LDAP.
    """
    mode = (auth_mode or "auto").strip().lower()
    if mode not in {"auto", "local", "ldap"}:
        mode = "auto"
    username = (username or "").strip()
    password = password or ""

    # Локальный супер-админ входит априори и не зависит от LDAP.
    if mode in {"auto", "local"} and username == settings.LOCAL_ADMIN_USER:
        if _local_credentials_ok(username, password):
            return _local_admin_user(session)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный логин или пароль",
        )

    if mode == "local":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный логин или пароль",
        )
    if mode == "auto" and settings.AUTH_MODE.lower() != "ldap":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный логин или пароль",
        )
    return _ldap_login(session, username, password)


def get_current_user(request: Request, session: Session = Depends(get_session)) -> User:
    user_id = request.session.get("user_id")
    if user_id is None:
        raise HTTPException(status_code=401, detail="Unauthenticated.")
    user = session.get(User, user_id)
    if user is None or user.deleted_at is not None:
        request.session.clear()
        raise HTTPException(status_code=401, detail="Unauthenticated.")
    if not (user.is_moderator or user.is_admin):
        # Роль могли снять после входа: закрываем сессию.
        request.session.clear()
        raise HTTPException(
            status_code=403, detail="Нет доступа. Обратитесь к администратору."
        )
    return user


def require_moderator(user: User = Depends(get_current_user)) -> User:
    if not (user.is_moderator or user.is_admin):
        raise HTTPException(status_code=403, detail="You are not authorized to access this page")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Administrator access required")
    return user
