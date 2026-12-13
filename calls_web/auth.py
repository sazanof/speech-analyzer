import secrets
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from sqlmodel import Session, select

from calls_web.database import get_session
from calls_web.models import User
from calls_web.settings import settings


def _upsert_user(
    session: Session,
    *,
    username: str,
    email: Optional[str] = None,
    firstname: Optional[str] = None,
    lastname: Optional[str] = None,
    department: Optional[str] = None,
    position: Optional[str] = None,
    phone: Optional[str] = None,
    dn: Optional[str] = None,
    organization: Optional[str] = None,
    is_moderator: bool = False,
    is_admin: bool = False,
) -> User:
    user = session.exec(select(User).where(User.username == username)).first()
    if user is None:
        user = User(username=username)
        session.add(user)

    user.email = email or user.email
    user.firstname = firstname or user.firstname
    user.lastname = lastname or user.lastname
    user.department = department or user.department
    user.position = position or user.position
    user.phone = phone or user.phone
    user.dn = dn or user.dn
    user.organization = organization or user.organization
    user.is_moderator = is_moderator
    user.is_admin = is_admin
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def _local_login(session: Session, username: str, password: str) -> User:
    valid_user = secrets.compare_digest(username, settings.LOCAL_ADMIN_USER)
    valid_password = secrets.compare_digest(password, settings.LOCAL_ADMIN_PASSWORD)
    if not (valid_user and valid_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Username or password is incorrect",
        )
    return _upsert_user(
        session,
        username=username,
        email="admin@localhost",
        firstname="Local",
        lastname="Admin",
        is_moderator=True,
        is_admin=True,
    )


def _ldap_login(session: Session, username: str, password: str) -> User:
    try:
        from ldap3 import ALL, Connection, Server
        from ldap3.utils.conv import escape_filter_chars
    except ImportError as exc:  # pragma: no cover - dependency is optional for local mode
        raise HTTPException(status_code=500, detail="ldap3 is not installed") from exc

    if not settings.LDAP_SERVER or not settings.LDAP_BASE_DN:
        raise HTTPException(status_code=500, detail="LDAP is not configured")

    server = Server(settings.LDAP_SERVER, port=settings.LDAP_PORT, use_ssl=settings.LDAP_USE_SSL, get_info=ALL)

    bind_user = settings.LDAP_BIND_DN or None
    bind_password = settings.LDAP_BIND_PASSWORD or None
    conn = Connection(server, user=bind_user, password=bind_password, auto_bind=True, read_only=True)
    try:
        user_filter = settings.LDAP_USER_FILTER.format(username=escape_filter_chars(username))
        conn.search(
            search_base=settings.LDAP_BASE_DN,
            search_filter=user_filter,
            attributes=["sAMAccountName", "mail", "givenName", "sn", "department", "title", "telephoneNumber", "company"],
            size_limit=1,
        )
        if not conn.entries:
            raise HTTPException(status_code=401, detail="Username or password is incorrect")

        entry = conn.entries[0]
        user_dn = entry.entry_dn
        attrs = {attr: (entry[attr].value if attr in entry else None) for attr in entry}

        # Verify the password by binding as the user.
        Connection(server, user=user_dn, password=password, auto_bind=True, read_only=True).unbind()

        is_moderator = False
        if settings.LDAP_ADMIN_GROUP_DN:
            conn.search(
                search_base=settings.LDAP_ADMIN_GROUP_DN,
                search_filter=f"(member={escape_filter_chars(user_dn)})",
                attributes=[],
                size_limit=1,
            )
            is_moderator = bool(conn.entries)

        return _upsert_user(
            session,
            username=username,
            email=attrs.get("mail"),
            firstname=attrs.get("givenName"),
            lastname=attrs.get("sn"),
            department=attrs.get("department"),
            position=attrs.get("title"),
            phone=attrs.get("telephoneNumber"),
            dn=user_dn,
            organization=attrs.get("company"),
            is_moderator=is_moderator,
            is_admin=is_moderator,
        )
    finally:
        conn.unbind()


def authenticate(session: Session, username: str, password: str) -> User:
    if settings.AUTH_MODE.lower() == "local":
        return _local_login(session, username, password)
    return _ldap_login(session, username, password)


def get_current_user(request: Request, session: Session = Depends(get_session)) -> User:
    user_id = request.session.get("user_id")
    if user_id is None:
        raise HTTPException(status_code=401, detail="Unauthenticated.")
    user = session.get(User, user_id)
    if user is None or user.deleted_at is not None:
        request.session.clear()
        raise HTTPException(status_code=401, detail="Unauthenticated.")
    return user


def require_moderator(user: User = Depends(get_current_user)) -> User:
    if not (user.is_moderator or user.is_admin):
        raise HTTPException(status_code=403, detail="You are not authorized to access this page")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Administrator access required")
    return user
