"""Интеграция с LDAP/Active Directory: вход и синхронизация пользователей.

Логин — ``sAMAccountName``. Профиль пользователя хранится в ``users``;
пароли в приложении не сохраняются, проверка идёт bind'ом в AD.
Роли (``is_moderator``/``is_admin``) назначаются вручную в UI и никогда
не перезаписываются синхронизацией.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Iterable, Iterator, Optional

from sqlalchemy import func
from sqlmodel import Session, select

from calls_web.models import User
from calls_web.settings import settings

logger = logging.getLogger(__name__)

ATTRIBUTES = [
    "sAMAccountName",
    "mail",
    "givenName",
    "sn",
    "telephoneNumber",
    "department",
    "title",
    "company",
    "displayName",
    "distinguishedName",
]

PROFILE_FIELDS = (
    "dn",
    "email",
    "firstname",
    "lastname",
    "phone",
    "department",
    "position",
    "organization",
)


class LdapError(RuntimeError):
    """Ошибка подключения к LDAP или поиска в нём."""


@dataclass(frozen=True)
class LdapUser:
    dn: str
    username: str
    email: Optional[str] = None
    firstname: Optional[str] = None
    lastname: Optional[str] = None
    phone: Optional[str] = None
    department: Optional[str] = None
    position: Optional[str] = None
    organization: Optional[str] = None


def is_configured() -> bool:
    return settings.ldap_configured


def _ldap3():
    try:
        from ldap3 import NONE, Connection, Server
    except ImportError as exc:  # pragma: no cover - зависимость опциональна для local-режима
        raise LdapError("ldap3 не установлен") from exc
    return Connection, Server, NONE


def _server():
    _connection, Server, NONE = _ldap3()
    return Server(
        settings.LDAP_SERVER,
        port=settings.LDAP_PORT,
        use_ssl=settings.LDAP_USE_SSL,
        get_info=NONE,
        connect_timeout=settings.LDAP_TIMEOUT,
    )


def _connection(user: Optional[str] = None, password: Optional[str] = None):
    Connection, _server_cls, _none = _ldap3()
    if not is_configured():
        raise LdapError(
            "LDAP не настроен: заполните CALLS_LDAP_SERVER и CALLS_LDAP_BASE_DN "
            "(или CALLS_LDAP_USERS_BASE_DN)"
        )
    try:
        return Connection(
            _server(),
            user=user or None,
            password=password or None,
            auto_bind=True,
            read_only=True,
            receive_timeout=settings.LDAP_TIMEOUT,
        )
    except Exception as exc:  # noqa: BLE001 - любая сетевая ошибка = LDAP недоступен
        raise LdapError(f"Не удалось подключиться к LDAP: {exc}") from exc


def _service_connection():
    return _connection(settings.LDAP_BIND_DN, settings.LDAP_BIND_PASSWORD)


def _user_filter(username: str) -> str:
    from ldap3.utils.conv import escape_filter_chars

    template = settings.LDAP_USER_FILTER or "(sAMAccountName={username})"
    escaped = escape_filter_chars(username)
    try:
        return template.format(username=escaped)
    except (KeyError, IndexError, ValueError):
        return template


def _first(value):
    if isinstance(value, (list, tuple, set)):
        value = next(iter(value), None)
    if isinstance(value, bytes):
        value = value.decode("utf-8", "ignore")
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def _from_attributes(dn: Optional[str], attributes: dict) -> Optional[LdapUser]:
    username = _first(attributes.get("sAMAccountName"))
    if not username:
        return None
    return LdapUser(
        dn=dn or _first(attributes.get("distinguishedName")) or "",
        username=str(username),
        email=_first(attributes.get("mail")),
        firstname=_first(attributes.get("givenName")),
        lastname=_first(attributes.get("sn")),
        phone=_first(attributes.get("telephoneNumber")),
        department=_first(attributes.get("department")),
        position=_first(attributes.get("title")),
        organization=_first(attributes.get("company")),
    )


def _parse_entry(entry) -> Optional[LdapUser]:
    return _from_attributes(entry.entry_dn, entry.entry_attributes_as_dict)


def _parse_paged_entry(entry: dict) -> Optional[LdapUser]:
    return _from_attributes(entry.get("dn"), entry.get("attributes") or {})


def find_user(username: str) -> Optional[LdapUser]:
    """Ищет пользователя по sAMAccountName под сервисной учётной записью."""
    conn = _service_connection()
    try:
        try:
            conn.search(
                settings.ldap_users_base_dn,
                _user_filter(username),
                attributes=ATTRIBUTES,
                size_limit=1,
            )
        except Exception as exc:  # noqa: BLE001
            raise LdapError(f"Ошибка поиска в LDAP: {exc}") from exc
        if not conn.entries:
            return None
        return _parse_entry(conn.entries[0])
    finally:
        conn.unbind()


def authenticate(username: str, password: str) -> Optional[LdapUser]:
    """Проверяет пароль bind'ом от имени пользователя. None — неверные данные."""
    if not password:
        return None
    entry = find_user(username)
    if entry is None or not entry.dn:
        return None
    Connection, _server_cls, _none = _ldap3()
    try:
        conn = Connection(
            _server(),
            user=entry.dn,
            password=password,
            auto_bind=False,
            read_only=True,
            receive_timeout=settings.LDAP_TIMEOUT,
        )
    except Exception:  # noqa: BLE001 - недоступность LDAP
        return None
    try:
        return entry if conn.bind() else None
    except Exception:  # noqa: BLE001 - неверный пароль
        return None
    finally:
        conn.unbind()


def iter_users() -> Iterator[LdapUser]:
    """Перебирает всех пользователей из LDAP_USERS_BASE_DN с постраничным поиском."""
    conn = _service_connection()
    try:
        try:
            entries = conn.extend.standard.paged_search(
                search_base=settings.ldap_users_base_dn,
                search_filter=settings.LDAP_SYNC_FILTER,
                attributes=ATTRIBUTES,
                paged_size=max(1, settings.LDAP_SYNC_PAGE_SIZE),
                generator=True,
            )
            for entry in entries:
                if entry.get("type") != "searchResEntry":
                    continue
                parsed = _parse_paged_entry(entry)
                if parsed is not None:
                    yield parsed
        except Exception as exc:  # noqa: BLE001
            raise LdapError(f"Ошибка чтения пользователей из LDAP: {exc}") from exc
    finally:
        conn.unbind()


def find_local_user(session: Session, ldap_user: LdapUser) -> Optional[User]:
    if ldap_user.dn:
        user = session.exec(select(User).where(User.dn == ldap_user.dn)).first()
        if user is not None:
            return user
    return session.exec(
        select(User).where(func.lower(User.username) == ldap_user.username.lower())
    ).first()


def upsert_user(session: Session, ldap_user: LdapUser) -> tuple[User, str]:
    """Создаёт/обновляет пользователя. Возвращает (user, состояние)."""
    user = find_local_user(session, ldap_user)
    if user is None:
        user = User(
            username=ldap_user.username,
            email=ldap_user.email,
            firstname=ldap_user.firstname,
            lastname=ldap_user.lastname,
            phone=ldap_user.phone,
            department=ldap_user.department,
            position=ldap_user.position,
            organization=ldap_user.organization,
            dn=ldap_user.dn or None,
            is_moderator=False,
            is_admin=False,
        )
        session.add(user)
        session.flush()
        return user, "created"

    changed = False
    if ldap_user.username and user.username != ldap_user.username:
        user.username = ldap_user.username
        changed = True
    for field in PROFILE_FIELDS:
        value = getattr(ldap_user, field)
        if not value:
            # Пустые атрибуты AD не затирают уже сохранённый профиль.
            continue
        if getattr(user, field) != value:
            setattr(user, field, value)
            changed = True

    restored = user.deleted_at is not None
    if restored:
        user.deleted_at = None
        changed = True

    if changed:
        user.updated_at = datetime.now()
        session.add(user)
        session.flush()
    if restored:
        return user, "restored"
    if changed:
        return user, "updated"
    return user, "unchanged"


def sync_users(
    session: Session,
    source: Optional[Callable[[], Iterable[LdapUser]]] = None,
    deactivate_missing: Optional[bool] = None,
) -> dict:
    """Синхронизирует пользователей из LDAP. Роли не меняет."""
    if source is None:
        if not is_configured():
            raise LdapError(
                "LDAP не настроен: заполните CALLS_LDAP_SERVER и CALLS_LDAP_BASE_DN "
                "(или CALLS_LDAP_USERS_BASE_DN)"
            )
        source = iter_users
    if deactivate_missing is None:
        deactivate_missing = settings.LDAP_SYNC_DEACTIVATE_MISSING

    try:
        entries = list(source())
    except LdapError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise LdapError(f"Ошибка чтения пользователей из LDAP: {exc}") from exc

    if not entries:
        # Защита от неверного фильтра/base DN: не деактивируем всех подряд.
        raise LdapError(
            "LDAP вернул 0 пользователей — синхронизация отменена, изменения не применены"
        )

    counters = {
        "total": len(entries),
        "created": 0,
        "updated": 0,
        "unchanged": 0,
        "restored": 0,
        "deactivated": 0,
    }
    seen_dns: set[str] = set()
    seen_usernames: set[str] = set()

    for entry in entries:
        if entry.dn:
            seen_dns.add(entry.dn.casefold())
        if entry.username:
            seen_usernames.add(entry.username.casefold())
        _user, state = upsert_user(session, entry)
        counters[state] += 1

    if deactivate_missing:
        active_users = session.exec(
            select(User).where(
                User.dn.is_not(None),
                User.dn != "",
                User.deleted_at.is_(None),
            )
        ).all()
        local_admin = (settings.LOCAL_ADMIN_USER or "").casefold()
        for user in active_users:
            if (user.username or "").casefold() == local_admin:
                continue
            if (user.dn or "").casefold() in seen_dns:
                continue
            if (user.username or "").casefold() in seen_usernames:
                continue
            user.deleted_at = datetime.now()
            user.updated_at = datetime.now()
            session.add(user)
            counters["deactivated"] += 1

    session.commit()
    logger.info("LDAP sync finished: %s", counters)
    return counters
