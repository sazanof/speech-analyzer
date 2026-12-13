import json
import logging
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, create_engine, inspect, text
from sqlmodel import Session

from calls_web.database import engine as target_engine
from calls_web.models import (
    Call,
    DashboardPanel,
    Employee,
    EmployeeGroup,
    Group,
    Scenario,
    ScenarioOperation,
    Search,
    Status,
    User,
    UserDashboard,
    VirtualNumber,
)
from calls_web.settings import settings

logger = logging.getLogger(__name__)

TABLES = [
    ("users", User),
    ("employees", Employee),
    ("virtual_numbers", VirtualNumber),
    ("scenarios", Scenario),
    ("scenario_operations", ScenarioOperation),
    ("statuses", Status),
    ("groups", Group),
    ("employee_groups", EmployeeGroup),
    ("searches", Search),
    ("user_dashboards", UserDashboard),
    ("dashboard_panels", DashboardPanel),
    ("calls", Call),
]

JSON_COLUMNS = {
    "employees": {
        "allowed_call_types",
        "in_external_allowed_directions",
        "in_internal_allowed_directions",
        "allowed_out_call_types",
        "out_external_allowed_directions",
        "out_internal_allowed_directions",
    },
    "searches": {"employees", "departments", "numbers", "scenarios", "operations", "options"},
    "dashboard_panels": {"options", "filter"},
    "calls": {"group_ids", "employee_ids", "tags"},
}


def _decode_json(value: Any) -> Any:
    if isinstance(value, str) and value:
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def _decode_datetime(value: Any) -> Any:
    if isinstance(value, datetime) or value is None:
        return value
    if isinstance(value, str) and value:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d.%m.%Y %H:%M:%S"):
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
        except ValueError:
            return value
    return value


def import_legacy(source_url: str | None = None, truncate: bool = False) -> dict:
    source_url = source_url or settings.LEGACY_MYSQL_URL
    if not source_url:
        raise ValueError("CALLS_LEGACY_MYSQL_URL is not configured")

    source_engine = create_engine(source_url)
    counters: dict[str, int] = {}

    with source_engine.connect() as source:
        source_tables = set(inspect(source).get_table_names())
        with Session(target_engine) as target:
            if truncate:
                target_table_names = set(inspect(target_engine).get_table_names())
                for table_name, _model in reversed(TABLES):
                    if table_name in target_table_names:
                        target.execute(text(f'DELETE FROM "{table_name}"'))
                target.commit()

            for table_name, model in TABLES:
                if table_name not in source_tables:
                    logger.warning("Legacy table %s is missing; skipped", table_name)
                    continue

                target_columns = model.__table__.columns
                rows = source.execute(text(f"SELECT * FROM `{table_name}`")).mappings().all()
                payload = []
                for row in rows:
                    item = {}
                    for key, value in row.items():
                        if key not in target_columns:
                            continue
                        if key in JSON_COLUMNS.get(table_name, set()):
                            value = _decode_json(value)
                        elif isinstance(target_columns[key].type, DateTime):
                            value = _decode_datetime(value)
                        item[key] = value
                    payload.append(item)

                if payload:
                    target.execute(model.__table__.insert(), payload)
                    target.commit()
                counters[table_name] = len(payload)

            _reset_sequences(target)

    source_engine.dispose()
    logger.info("Legacy import finished: %s", counters)
    return counters


def _reset_sequences(session: Session) -> None:
    if target_engine.dialect.name != "postgresql":
        return
    for table_name, _model in TABLES:
        session.execute(
            text(
                "SELECT setval(pg_get_serial_sequence(:table, 'id'), "
                "COALESCE((SELECT MAX(id) FROM " + table_name + "), 1))"
            ),
            {"table": table_name},
        )
    session.commit()
