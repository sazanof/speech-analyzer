from io import BytesIO
from typing import Iterable

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from sqlmodel import Session, select

from calls_web.models import Employee
from calls_web.services.calls import serialize_call

HEADERS = [
    "Call session ID",
    "Contact phone number",
    "Start time",
    "Direction",
    "Call status",
    "Call source",
    "Virtual number",
    "Scenario operation",
    "Total time duration",
    "Talk time duration",
    "Internal",
    "Employees",
    "Wait time duration",
    "Date",
    "Time",
    "Text",
    "User",
    "Extension",
    "Answered time",
    "Finish time",
    "Call record duration",
    "Last scenario operation",
    "Client tags",
    "Operator tags",
    "Created at",
    "Updated at",
    "Is unique lost",
    "Comment",
]


def _tags(tags: list | None, dictionary_type: str) -> str:
    return "\n".join(
        str(tag.get("dictionary_name"))
        for tag in (tags or [])
        if tag.get("dictionary_type") in ("both", dictionary_type)
    )


def build_calls_xlsx(session: Session, calls: Iterable) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Calls"
    sheet.append(HEADERS)
    for cell in sheet[1]:
        cell.font = Font(bold=True)

    for call in calls:
        data = serialize_call(session, call, include_related=False)
        start = call.start_time
        user = data.get("employee", {}) or {}
        user_info = user.get("user") or {}
        full_name = (
            f"{user_info.get('firstname') or ''} {user_info.get('lastname') or ''}".strip()
            or user.get("full_name")
        )
        employee_ids = [int(value) for value in (data.get("employee_ids") or [])]
        employees = (
            session.exec(select(Employee).where(Employee.employee_id.in_(employee_ids))).all()
            if employee_ids
            else []
        )
        employees_text = "\n".join(employee.last_name or employee.full_name or "" for employee in employees)
        sheet.append(
            [
                data.get("call_session_id"),
                data.get("contact_phone_number"),
                data.get("start_time"),
                "Incoming" if data.get("direction") == "in" else "Outgoing",
                data.get("call_status"),
                data.get("call_source"),
                (data.get("virtual_number") or {}).get("number"),
                (data.get("operation") or {}).get("name"),
                data.get("total_time_duration"),
                data.get("talk_time_duration"),
                "Internal" if data.get("is_internal") else "External",
                employees_text,
                data.get("wait_time_duration"),
                start.strftime("%d.%m.%Y") if start else None,
                start.strftime("%H:%M:%S") if start else None,
                data.get("conversation"),
                full_name,
                user.get("extension_number"),
                data.get("answer_time"),
                data.get("finish_time"),
                data.get("call_record_duration"),
                data.get("last_scenario_operation_id"),
                _tags(data.get("tags"), "client"),
                _tags(data.get("tags"), "operator"),
                data.get("created_at"),
                data.get("updated_at"),
                "Yes" if data.get("unique") else "No",
                data.get("comment"),
            ]
        )

    widths = [22, 18, 20, 12, 14, 16, 16, 24, 12, 12, 12, 24, 14, 12, 10, 60, 24, 12, 20, 20, 14, 18, 28, 28, 20, 20, 14, 40]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width

    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue()
