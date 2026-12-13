import logging
from datetime import datetime, time

from sqlmodel import Session, select

from calls_web.models import Call, Employee, Search, User
from calls_web.services.calls import get_calls
from calls_web.services.export import build_calls_xlsx
from calls_web.services.notifications import send_mail

logger = logging.getLogger(__name__)


def send_search_reports(session: Session) -> int:
    searches = session.exec(select(Search).where(Search.notifications.is_(True))).all()
    sent = 0
    today = datetime.now()
    payload = {
        "active_search_id": None,
        "range": [today.strftime("%d.%m.%Y"), today.strftime("%d.%m.%Y")],
        "record": 2,
        "page": 1,
        "limit": 100000,
    }
    for search in searches:
        user = session.get(User, search.user_id)
        if user is None or not user.email or user.deleted_at is not None:
            continue
        if not (user.is_moderator or user.is_admin):
            continue
        payload["active_search_id"] = search.id
        try:
            calls, _search, _total = get_calls(session, user, payload)
        except (LookupError, ValueError) as exc:
            logger.warning("Cannot build report for search %s: %s", search.id, exc)
            continue
        content = build_calls_xlsx(session, calls)
        ok = send_mail(
            user.email,
            f"Отчёт по поиску: {search.name}",
            f"Отчёт за {today.strftime('%d.%m.%Y')} во вложении.",
            attachments=[("calls.xlsx", content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")],
        )
        sent += int(ok)
    return sent


def send_operator_workload(session: Session) -> int:
    searches = session.exec(select(Search).where(Search.notifications.is_(True))).all()
    sent = 0
    start = datetime.combine(datetime.now().date(), time.min)
    for search in searches:
        user = session.get(User, search.user_id)
        if user is None or not user.email or user.deleted_at is not None:
            continue
        lines = [f"Нагрузка операторов: {search.name}", ""]
        for employee_id in search.employees or []:
            employee = session.get(Employee, employee_id)
            if employee is None:
                continue
            calls = session.exec(
                select(Call).where(
                    Call.employee_id == employee.id,
                    Call.start_time >= start,
                )
            ).all()
            incoming = len([call for call in calls if call.direction == "in"])
            outgoing = len([call for call in calls if call.direction == "out"])
            lines.append(f"{employee.full_name or employee.login}: in={incoming}, out={outgoing}")
        if send_mail(user.email, f"Нагрузка операторов: {search.name}", "\n".join(lines)):
            sent += 1
    return sent
