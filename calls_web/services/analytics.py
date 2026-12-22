"""Аналитические виджеты дашборда.

Все метрики считаются по правилам выбранной поисковой модели (общие условия
из ``calls_web.services.calls.build_call_conditions``). Тяжёлые агрегаты
выполняются в SQL: в браузер уходят только сгруппированные корзины, а не
полные строки звонков. Для SQLite (тесты и локальная разработка) тяжёлые
JSON-метрики качества считаются в Python по выборке без поля ``conversation``.
"""

from __future__ import annotations

import logging
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any, Optional

from sqlalchemy import Integer, and_, case, func, or_, select, text
from sqlmodel import Session

from calls_web.models import Call, Employee, Search, User
from calls_web.services.calls import build_call_conditions, get_search

logger = logging.getLogger(__name__)

PERIOD_PRESETS = ("hour", "day", "week", "days")
MAX_PERIOD_DAYS = 365
MAX_BUCKETS = 500
MAX_TOP_ITEMS = 10

CATALOG: list[dict] = [
    {
        "key": "calls",
        "title_key": "Calls",
        "icon": "mdi-phone",
        "types": [
            {
                "key": "calls_dynamics",
                "title_key": "Calls dynamics",
                "description_key": "Calls dynamics description",
                "chart": "line",
            },
            {
                "key": "calls_status",
                "title_key": "Calls by status",
                "description_key": "Calls by status description",
                "chart": "pie",
            },
            {
                "key": "calls_direction",
                "title_key": "Calls by direction",
                "description_key": "Calls by direction description",
                "chart": "pie",
            },
            {
                "key": "calls_by_hour",
                "title_key": "Calls by hour",
                "description_key": "Calls by hour description",
                "chart": "bar",
            },
            {
                "key": "calls_by_weekday",
                "title_key": "Calls by weekday",
                "description_key": "Calls by weekday description",
                "chart": "bar",
            },
            {
                "key": "calls_heatmap",
                "title_key": "Activity heatmap",
                "description_key": "Activity heatmap description",
                "chart": "heatmap",
            },
            {
                "key": "calls_duration",
                "title_key": "Call duration dynamics",
                "description_key": "Call duration dynamics description",
                "chart": "line",
            },
            {
                "key": "calls_kpi",
                "title_key": "Calls KPI",
                "description_key": "Calls KPI description",
                "chart": "kpi",
            },
        ],
    },
    {
        "key": "quality",
        "title_key": "Quality",
        "icon": "mdi-star-circle-outline",
        "types": [
            {
                "key": "quality_dynamics",
                "title_key": "Quality dynamics",
                "description_key": "Quality dynamics description",
                "chart": "line",
            },
            {
                "key": "quality_severity",
                "title_key": "Severity distribution",
                "description_key": "Severity distribution description",
                "chart": "pie",
            },
            {
                "key": "quality_top_tags",
                "title_key": "Top tags",
                "description_key": "Top tags description",
                "chart": "bar",
            },
            {
                "key": "quality_employees",
                "title_key": "Quality by manager",
                "description_key": "Quality by manager description",
                "chart": "bar",
            },
        ],
    },
    {
        "key": "lost",
        "title_key": "Lost calls",
        "icon": "mdi-phone-missed",
        "types": [
            {
                "key": "lost_dynamics",
                "title_key": "Lost calls dynamics",
                "description_key": "Lost calls dynamics description",
                "chart": "line",
            },
            {
                "key": "lost_reasons",
                "title_key": "Lost reasons",
                "description_key": "Lost reasons description",
                "chart": "bar",
            },
            {
                "key": "lost_kpi",
                "title_key": "Lost KPI",
                "description_key": "Lost KPI description",
                "chart": "kpi",
            },
        ],
    },
    {
        "key": "employees",
        "title_key": "Employees",
        "icon": "mdi-account-group-outline",
        "types": [
            {
                "key": "employees_load",
                "title_key": "Employee workload",
                "description_key": "Employee workload description",
                "chart": "bar",
            },
            {
                "key": "employees_duration",
                "title_key": "Employee duration",
                "description_key": "Employee duration description",
                "chart": "bar",
            },
        ],
    },
    {
        "key": "coverage",
        "title_key": "Data coverage",
        "icon": "mdi-database-check-outline",
        "types": [
            {
                "key": "coverage_dynamics",
                "title_key": "Coverage dynamics",
                "description_key": "Coverage dynamics description",
                "chart": "line",
            },
            {
                "key": "coverage_summary",
                "title_key": "Coverage summary",
                "description_key": "Coverage summary description",
                "chart": "kpi",
            },
        ],
    },
]

WIDGET_TYPES: dict[str, dict] = {}
for _group in CATALOG:
    for _type in _group["types"]:
        WIDGET_TYPES[_type["key"]] = {**_type, "group": _group["key"]}

WEEKDAY_KEYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
SEVERITY_KEYS = ("positive", "none", "low", "medium", "high", "critical")


@dataclass(frozen=True)
class Period:
    preset: str
    days: int
    from_dt: datetime
    to_dt: datetime
    bucket_unit: str
    keys: list[datetime]
    labels: list[str]


def _safe_int(value: Any) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _week_start(value: date) -> date:
    return value - timedelta(days=value.weekday())


def _floor_five_minutes(value: datetime) -> datetime:
    value = value.replace(second=0, microsecond=0)
    return value - timedelta(minutes=value.minute % 5)


def _bucket_keys(from_dt: datetime, to_dt: datetime, unit: str) -> list[datetime]:
    keys: list[datetime] = []
    if unit == "5min":
        current = _floor_five_minutes(from_dt)
        while current <= to_dt:
            keys.append(current)
            current += timedelta(minutes=5)
    elif unit == "hour":
        current = from_dt.replace(minute=0, second=0, microsecond=0)
        while current <= to_dt:
            keys.append(current)
            current += timedelta(hours=1)
    elif unit == "day":
        current_date = from_dt.date()
        while current_date <= to_dt.date():
            keys.append(datetime.combine(current_date, time.min))
            current_date += timedelta(days=1)
    elif unit == "week":
        current_date = _week_start(from_dt.date())
        while current_date <= to_dt.date():
            keys.append(datetime.combine(current_date, time.min))
            current_date += timedelta(days=7)
    else:
        raise ValueError("Некорректный шаг группировки")
    return keys


def _bucket_label(value: datetime, unit: str) -> str:
    if unit == "5min":
        return value.strftime("%H:%M")
    if unit == "hour":
        return value.strftime("%d.%m %H:00")
    return value.strftime("%d.%m")


def resolve_period(preset: str, days: Any = None, now: Optional[datetime] = None) -> Period:
    preset = str(preset or "day")
    if preset not in PERIOD_PRESETS:
        raise ValueError("Некорректный период")
    now = now or datetime.now()

    if preset == "days":
        try:
            days_value = int(days or 0)
        except (TypeError, ValueError):
            raise ValueError("Некорректное количество дней")
        if days_value < 1 or days_value > MAX_PERIOD_DAYS:
            raise ValueError(f"Количество дней должно быть от 1 до {MAX_PERIOD_DAYS}")
        today = now.date()
        from_dt = datetime.combine(today - timedelta(days=days_value - 1), time.min)
        to_dt = now
        unit = "week" if days_value > 60 else "day"
        stored_days = days_value
    elif preset == "hour":
        from_dt = now - timedelta(hours=1)
        to_dt = now
        unit = "5min"
        stored_days = 1
    elif preset == "day":
        from_dt = now - timedelta(hours=24)
        to_dt = now
        unit = "hour"
        stored_days = 1
    else:  # week
        today = now.date()
        from_dt = datetime.combine(today - timedelta(days=6), time.min)
        to_dt = now
        unit = "day"
        stored_days = 1

    keys = _bucket_keys(from_dt, to_dt, unit)
    if len(keys) > MAX_BUCKETS:
        # Для стандартных пресетов это недостижимо, но защищаемся от
        # случайного изменения шага в будущем.
        keys = keys[-MAX_BUCKETS:]
        from_dt = keys[0]
    labels = [_bucket_label(key, unit) for key in keys]
    return Period(
        preset=preset,
        days=stored_days,
        from_dt=from_dt,
        to_dt=to_dt,
        bucket_unit=unit,
        keys=keys,
        labels=labels,
    )


def _dialect_name(session: Session) -> str:
    bind = session.get_bind()
    return bind.dialect.name if bind is not None else ""


def _sql_bucket_unit(unit: str) -> str:
    return {
        "5min": "minute",
        "hour": "hour",
        "day": "day",
        "week": "day",
    }[unit]


def _bucket_expr(session: Session, unit: str):
    name = _dialect_name(session)
    if name == "postgresql":
        return func.date_trunc(unit, Call.start_time)
    if name == "sqlite":
        fmt = {
            "minute": "%Y-%m-%d %H:%M:00",
            "hour": "%Y-%m-%d %H:00:00",
            "day": "%Y-%m-%d 00:00:00",
        }[unit]
        return func.strftime(fmt, Call.start_time)
    raise ValueError("Диалект базы данных не поддерживается аналитикой")


def _parse_bucket(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    if isinstance(value, date):
        return datetime.combine(value, time.min)
    raw = str(value).strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(raw).replace(tzinfo=None)
    except ValueError:
        return datetime.strptime(raw[:19], "%Y-%m-%d %H:%M:%S")


def _to_bucket_key(value: Any, unit: str) -> datetime:
    parsed = _parse_bucket(value)
    if unit == "5min":
        return _floor_five_minutes(parsed)
    if unit == "hour":
        return parsed.replace(minute=0, second=0, microsecond=0)
    if unit == "day":
        return parsed.replace(hour=0, minute=0, second=0, microsecond=0)
    if unit == "week":
        return datetime.combine(_week_start(parsed.date()), time.min)
    raise ValueError("Некорректный шаг группировки")


def _time_conditions(period: Period) -> list:
    return [
        Call.start_time >= period.from_dt,
        Call.start_time <= period.to_dt,
    ]


def _hour_expr(session: Session):
    if _dialect_name(session) == "postgresql":
        return func.extract("hour", Call.start_time)
    return func.cast(func.strftime("%H", Call.start_time), Integer)


def _weekday_expr(session: Session):
    if _dialect_name(session) == "postgresql":
        return func.extract("isodow", Call.start_time)
    return func.cast(func.strftime("%w", Call.start_time), Integer)


def _normalize_weekday(value: Any, session: Session) -> int:
    raw = int(value)
    if _dialect_name(session) == "sqlite":
        # SQLite: 0 = воскресенье, 1 = понедельник. Приводим к 1..7 (Пн..Вс).
        return ((raw + 6) % 7) + 1
    return raw


def _empty_counts(period: Period) -> dict[datetime, int]:
    return {key: 0 for key in period.keys}


def _series_from_map(period: Period, values: dict[datetime, Any]) -> list:
    return [values.get(key) for key in period.keys]


def _pct(part: int, total: int) -> Optional[float]:
    if not total:
        return None
    return round(float(part) / float(total) * 100, 1)


def _avg(value: Any, digits: int = 1) -> Optional[float]:
    if value is None:
        return None
    return round(float(value), digits)


def _employee_names(session: Session, ids: list[int]) -> dict[int, str]:
    clean_ids = [int(item) for item in ids if item is not None]
    if not clean_ids:
        return {}
    rows = session.exec(
        select(
            Employee.id,
            Employee.full_name,
            Employee.first_name,
            Employee.last_name,
            Employee.login,
        ).where(Employee.id.in_(clean_ids))
    ).all()
    result: dict[int, str] = {}
    for employee_id, full_name, first_name, last_name, login in rows:
        name = (
            full_name
            or " ".join(filter(None, [first_name, last_name]))
            or login
            or f"#{employee_id}"
        )
        result[int(employee_id)] = name
    return result


# ---------------------------------------------------------------------------
# Звонки
# ---------------------------------------------------------------------------


def _calls_dynamics(session: Session, conditions: list, period: Period, _config: dict) -> dict:
    expr = _bucket_expr(session, _sql_bucket_unit(period.bucket_unit))
    rows = session.exec(
        select(expr.label("bucket"), Call.direction, func.count(Call.id))
        .where(*conditions, *_time_conditions(period))
        .group_by(expr, Call.direction)
    ).all()
    maps = {"in": _empty_counts(period), "out": _empty_counts(period)}
    for bucket, direction, count in rows:
        if direction not in maps:
            continue
        key = _to_bucket_key(bucket, period.bucket_unit)
        if key in maps[direction]:
            maps[direction][key] += int(count or 0)
    return {
        "chart": "line",
        "data": {
            "categories": period.labels,
            "series": [
                {"key": "in", "name": "in", "data": _series_from_map(period, maps["in"])},
                {"key": "out", "name": "out", "data": _series_from_map(period, maps["out"])},
            ],
        },
    }


def _calls_status(session: Session, conditions: list, period: Period, _config: dict) -> dict:
    rows = session.exec(
        select(Call.call_status, func.count(Call.id))
        .where(*conditions, *_time_conditions(period))
        .group_by(Call.call_status)
    ).all()
    items = [
        {"key": status or "unknown", "name": status or "unknown", "value": int(count or 0)}
        for status, count in rows
    ]
    items.sort(key=lambda item: item["value"], reverse=True)
    return {"chart": "pie", "data": {"items": items}}


def _calls_direction(session: Session, conditions: list, period: Period, _config: dict) -> dict:
    rows = session.exec(
        select(Call.direction, func.count(Call.id))
        .where(*conditions, *_time_conditions(period))
        .group_by(Call.direction)
    ).all()
    items = [
        {"key": direction or "unknown", "name": direction or "unknown", "value": int(count or 0)}
        for direction, count in rows
    ]
    items.sort(key=lambda item: item["value"], reverse=True)
    return {"chart": "pie", "data": {"items": items}}


def _calls_by_hour(session: Session, conditions: list, period: Period, _config: dict) -> dict:
    expr = _hour_expr(session)
    rows = session.exec(
        select(expr, func.count(Call.id))
        .where(*conditions, *_time_conditions(period))
        .group_by(expr)
    ).all()
    counts = {hour: 0 for hour in range(24)}
    for raw_hour, count in rows:
        hour = int(raw_hour) if raw_hour is not None else None
        if hour is not None and 0 <= hour < 24:
            counts[hour] += int(count or 0)
    return {
        "chart": "bar",
        "data": {
            "categories": [f"{hour:02d}:00" for hour in range(24)],
            "series": [
                {"key": "calls", "name": "Calls", "data": [counts[hour] for hour in range(24)]}
            ],
        },
    }


def _calls_by_weekday(session: Session, conditions: list, period: Period, _config: dict) -> dict:
    expr = _weekday_expr(session)
    rows = session.exec(
        select(expr, func.count(Call.id))
        .where(*conditions, *_time_conditions(period))
        .group_by(expr)
    ).all()
    counts = {weekday: 0 for weekday in range(1, 8)}
    for raw_weekday, count in rows:
        if raw_weekday is None:
            continue
        weekday = _normalize_weekday(raw_weekday, session)
        if weekday in counts:
            counts[weekday] += int(count or 0)
    return {
        "chart": "bar",
        "data": {
            "categories": WEEKDAY_KEYS,
            "series": [
                {"key": "calls", "name": "Calls", "data": [counts[day] for day in range(1, 8)]}
            ],
        },
    }


def _calls_heatmap(session: Session, conditions: list, period: Period, _config: dict) -> dict:
    hour_expr = _hour_expr(session)
    weekday_expr = _weekday_expr(session)
    rows = session.exec(
        select(hour_expr, weekday_expr, func.count(Call.id))
        .where(*conditions, *_time_conditions(period))
        .group_by(hour_expr, weekday_expr)
    ).all()
    values: list[list[int]] = []
    for raw_hour, raw_weekday, count in rows:
        if raw_hour is None or raw_weekday is None:
            continue
        hour = int(raw_hour)
        weekday = _normalize_weekday(raw_weekday, session)
        if 0 <= hour < 24 and 1 <= weekday <= 7:
            values.append([hour, weekday - 1, int(count or 0)])
    return {
        "chart": "heatmap",
        "data": {
            "x": [f"{hour:02d}:00" for hour in range(24)],
            "y": WEEKDAY_KEYS,
            "values": values,
        },
    }


def _calls_duration(session: Session, conditions: list, period: Period, _config: dict) -> dict:
    expr = _bucket_expr(session, _sql_bucket_unit(period.bucket_unit))
    rows = session.exec(
        select(
            expr.label("bucket"),
            func.avg(Call.talk_time_duration),
            func.avg(Call.total_time_duration),
            func.count(Call.id),
        )
        .where(*conditions, *_time_conditions(period))
        .group_by(expr)
    ).all()
    talk: dict[datetime, Any] = {key: None for key in period.keys}
    total: dict[datetime, Any] = {key: None for key in period.keys}
    for bucket, avg_talk, avg_total, _count in rows:
        key = _to_bucket_key(bucket, period.bucket_unit)
        if key in talk:
            talk[key] = _avg(avg_talk)
            total[key] = _avg(avg_total)
    return {
        "chart": "line",
        "data": {
            "categories": period.labels,
            "series": [
                {
                    "key": "avg_talk",
                    "name": "Average talk time",
                    "unit": "sec",
                    "data": _series_from_map(period, talk),
                },
                {
                    "key": "avg_total",
                    "name": "Average duration",
                    "unit": "sec",
                    "data": _series_from_map(period, total),
                },
            ],
        },
    }


def _calls_kpi(session: Session, conditions: list, period: Period, _config: dict) -> dict:
    lost_condition = and_(Call.call_status == "lost", Call.direction == "in")
    row = session.exec(
        select(
            func.count(Call.id),
            func.sum(case((Call.direction == "in", 1), else_=0)),
            func.sum(case((Call.direction == "out", 1), else_=0)),
            func.sum(case((lost_condition, 1), else_=0)),
            func.avg(Call.talk_time_duration),
            func.avg(Call.total_time_duration),
        ).where(*conditions, *_time_conditions(period))
    ).one()
    items = [
        {"key": "total_calls", "label": "Total calls", "value": int(row[0] or 0)},
        {"key": "incoming", "label": "Incoming", "value": int(row[1] or 0)},
        {"key": "outgoing", "label": "Outgoing", "value": int(row[2] or 0)},
        {"key": "lost_incoming", "label": "Lost incoming", "value": int(row[3] or 0)},
        {
            "key": "avg_talk",
            "label": "Average talk time",
            "value": _avg(row[4]) or 0,
            "unit": "sec",
        },
        {
            "key": "avg_total",
            "label": "Average duration",
            "value": _avg(row[5]) or 0,
            "unit": "sec",
        },
    ]
    return {"chart": "kpi", "data": {"items": items}}


# ---------------------------------------------------------------------------
# Потери
# ---------------------------------------------------------------------------


def _lost_filter() -> list:
    return [Call.call_status == "lost", Call.direction == "in"]


def _lost_dynamics(session: Session, conditions: list, period: Period, _config: dict) -> dict:
    expr = _bucket_expr(session, _sql_bucket_unit(period.bucket_unit))
    rows = session.exec(
        select(expr.label("bucket"), func.count(Call.id))
        .where(*conditions, *_time_conditions(period), *_lost_filter())
        .group_by(expr)
    ).all()
    counts = _empty_counts(period)
    for bucket, count in rows:
        key = _to_bucket_key(bucket, period.bucket_unit)
        if key in counts:
            counts[key] += int(count or 0)
    return {
        "chart": "line",
        "data": {
            "categories": period.labels,
            "series": [
                {
                    "key": "lost_incoming",
                    "name": "Lost incoming",
                    "data": _series_from_map(period, counts),
                }
            ],
        },
    }


def _lost_reasons(session: Session, conditions: list, period: Period, _config: dict) -> dict:
    count_expr = func.count(Call.id)
    rows = session.exec(
        select(Call.finish_reason, count_expr)
        .where(*conditions, *_time_conditions(period), *_lost_filter())
        .group_by(Call.finish_reason)
        .order_by(count_expr.desc())
        .limit(MAX_TOP_ITEMS)
    ).all()
    categories = [reason or "unknown" for reason, _count in rows]
    return {
        "chart": "bar",
        "data": {
            "categories": categories,
            "series": [
                {
                    "key": "calls",
                    "name": "Calls",
                    "data": [int(count or 0) for _reason, count in rows],
                }
            ],
        },
    }


def _lost_kpi(session: Session, conditions: list, period: Period, _config: dict) -> dict:
    lost_condition = and_(Call.call_status == "lost", Call.direction == "in")
    incoming_condition = Call.direction == "in"
    row = session.exec(
        select(
            func.sum(case((incoming_condition, 1), else_=0)),
            func.sum(case((lost_condition, 1), else_=0)),
            func.avg(case((incoming_condition, Call.wait_time_duration), else_=None)),
        ).where(*conditions, *_time_conditions(period))
    ).one()
    incoming = int(row[0] or 0)
    lost = int(row[1] or 0)
    items = [
        {"key": "lost_incoming", "label": "Lost incoming", "value": lost},
        {"key": "lost_share", "label": "Lost share", "value": _pct(lost, incoming) or 0, "unit": "pct"},
        {"key": "avg_wait", "label": "Average wait time", "value": _avg(row[2]) or 0, "unit": "sec"},
    ]
    return {"chart": "kpi", "data": {"items": items}}


# ---------------------------------------------------------------------------
# Сотрудники
# ---------------------------------------------------------------------------


def _employees_load(session: Session, conditions: list, period: Period, _config: dict) -> dict:
    rows = session.exec(
        select(Call.employee_id, Call.direction, func.count(Call.id))
        .where(*conditions, *_time_conditions(period), Call.employee_id.is_not(None))
        .group_by(Call.employee_id, Call.direction)
    ).all()
    totals: dict[int, dict[str, int]] = defaultdict(lambda: {"in": 0, "out": 0})
    for employee_id, direction, count in rows:
        if direction in ("in", "out"):
            totals[int(employee_id)][direction] += int(count or 0)
    top = sorted(
        totals.items(),
        key=lambda item: item[1]["in"] + item[1]["out"],
        reverse=True,
    )[:MAX_TOP_ITEMS]
    names = _employee_names(session, [employee_id for employee_id, _ in top])
    return {
        "chart": "bar",
        "data": {
            "categories": [names.get(employee_id, f"#{employee_id}") for employee_id, _ in top],
            "stacked": True,
            "series": [
                {
                    "key": "in",
                    "name": "in",
                    "data": [values["in"] for _employee_id, values in top],
                },
                {
                    "key": "out",
                    "name": "out",
                    "data": [values["out"] for _employee_id, values in top],
                },
            ],
        },
    }


def _employees_duration(session: Session, conditions: list, period: Period, _config: dict) -> dict:
    count_expr = func.count(Call.id)
    rows = session.exec(
        select(
            Call.employee_id,
            func.avg(Call.talk_time_duration),
            func.avg(Call.total_time_duration),
            count_expr,
        )
        .where(*conditions, *_time_conditions(period), Call.employee_id.is_not(None))
        .group_by(Call.employee_id)
        .order_by(count_expr.desc())
        .limit(MAX_TOP_ITEMS)
    ).all()
    names = _employee_names(session, [int(row[0]) for row in rows])
    return {
        "chart": "bar",
        "data": {
            "categories": [names.get(int(row[0]), f"#{row[0]}") for row in rows],
            "series": [
                {
                    "key": "avg_talk",
                    "name": "Average talk time",
                    "unit": "sec",
                    "data": [_avg(row[1]) or 0 for row in rows],
                },
                {
                    "key": "avg_total",
                    "name": "Average duration",
                    "unit": "sec",
                    "data": [_avg(row[2]) or 0 for row in rows],
                },
            ],
        },
    }


# ---------------------------------------------------------------------------
# Качество и теги
# ---------------------------------------------------------------------------


def _load_dictionary_meta(session: Session) -> dict[int, dict]:
    try:
        rows = session.execute(text("SELECT id, name, type, problem_score FROM dictionaries")).all()
    except Exception as exc:  # noqa: BLE001 - словари могут отсутствовать в тестовой БД
        logger.debug("Не удалось загрузить словари для аналитики: %s", exc)
        session.rollback()
        return {}
    result: dict[int, dict] = {}
    for row in rows:
        dictionary_id = _safe_int(row[0])
        if dictionary_id is None:
            continue
        result[dictionary_id] = {
            "id": dictionary_id,
            "name": row[1],
            "type": row[2] or "both",
            "problem_score": _safe_int(row[3]),
        }
    return result


def _severity_from_quality(max_score: int, problem_count: int, has_positive: bool) -> str:
    if problem_count <= 0:
        return "positive" if has_positive else "none"
    if max_score <= 3:
        return "low"
    if max_score <= 5:
        return "medium"
    if max_score <= 8:
        return "high"
    return "critical"


def _quality_score(max_score: int, problem_count: int) -> int:
    if problem_count <= 0:
        return 100
    penalty = max_score * 6 + max(0, problem_count - 1) * 4
    return max(0, 100 - penalty)


def _quality_records_python(session: Session, conditions: list, period: Period) -> list[dict]:
    rows = session.exec(
        select(
            Call.id,
            Call.start_time,
            Call.employee_id,
            Call.tags,
            Call.analyze_finished,
        ).where(*conditions, *_time_conditions(period))
    ).all()
    dictionaries = _load_dictionary_meta(session)
    records: list[dict] = []
    for call_id, start_time, employee_id, tags, analyze_finished in rows:
        if not (analyze_finished or tags):
            continue
        operator_tags: list[dict] = []
        for raw in tags or []:
            if not isinstance(raw, dict):
                continue
            dictionary_id = _safe_int(raw.get("dictionary_id"))
            meta = dictionaries.get(dictionary_id, {}) if dictionary_id else {}
            tag_type = meta.get("type") or raw.get("dictionary_type") or "both"
            if tag_type not in ("operator", "both"):
                continue
            if dictionary_id and dictionary_id in dictionaries:
                score = _safe_int(meta.get("problem_score"))
            else:
                score = _safe_int(raw.get("problem_score"))
            name = meta.get("name") or raw.get("dictionary_name") or f"#{dictionary_id}"
            operator_tags.append(
                {
                    "id": dictionary_id or 0,
                    "name": name,
                    "score": score,
                }
            )
        negative = [
            tag for tag in operator_tags if tag["score"] is not None and tag["score"] > 0
        ]
        positive = [tag for tag in operator_tags if tag["score"] == 0]
        max_score = max((tag["score"] for tag in negative), default=0)
        problem_count = len(negative)
        records.append(
            {
                "id": call_id,
                "start_time": start_time,
                "employee_id": employee_id,
                "max_score": max_score,
                "problem_count": problem_count,
                "has_positive": bool(positive),
                "quality_score": _quality_score(max_score, problem_count),
                "is_problem": problem_count > 0,
                "severity": _severity_from_quality(max_score, problem_count, bool(positive)),
                "negative_tags": negative,
            }
        )
    return records


def _pg_quality_cte(session: Session, conditions: list, period: Period) -> str:
    base = select(
        Call.id.label("id"),
        Call.start_time.label("start_time"),
        Call.employee_id.label("employee_id"),
        Call.tags.label("tags"),
        Call.analyze_finished.label("analyze_finished"),
    ).where(*conditions, *_time_conditions(period))
    dialect = session.get_bind().dialect
    base_sql = str(base.compile(dialect=dialect, compile_kwargs={"literal_binds": True}))
    return f"""
WITH base AS (
    {base_sql}
),
tag_rows AS (
    SELECT b.id, b.start_time, b.employee_id,
           CASE WHEN d.id IS NOT NULL THEN d.problem_score
                ELSE NULLIF(t.tag->>'problem_score', '')::int END AS score,
           COALESCE(d.type, t.tag->>'dictionary_type', 'both') AS tag_type,
           COALESCE(d.name, t.tag->>'dictionary_name', '') AS name,
           COALESCE(NULLIF(t.tag->>'dictionary_id', '')::int, 0) AS dictionary_id
    FROM base b
    LEFT JOIN LATERAL jsonb_array_elements(
        CASE
            WHEN jsonb_typeof(b.tags::jsonb) = 'array' THEN b.tags::jsonb
            ELSE '[]'::jsonb
        END
    ) AS t(tag) ON TRUE
    LEFT JOIN dictionaries d ON d.id = NULLIF(t.tag->>'dictionary_id', '')::int
    WHERE b.tags IS NOT NULL
),
per_call AS (
    SELECT b.id, b.start_time, b.employee_id,
           COALESCE(MAX(CASE WHEN tr.tag_type IN ('operator', 'both') AND tr.score > 0
                             THEN tr.score END), 0) AS max_score,
           COUNT(*) FILTER (
               WHERE tr.tag_type IN ('operator', 'both') AND tr.score > 0
           ) AS problem_count,
           MAX(CASE WHEN tr.tag_type IN ('operator', 'both') AND tr.score = 0
                    THEN 1 ELSE 0 END) AS has_positive
    FROM base b
    LEFT JOIN tag_rows tr ON tr.id = b.id
    WHERE b.analyze_finished
       OR (b.tags IS NOT NULL AND b.tags::text NOT IN ('[]', 'null'))
    GROUP BY b.id, b.start_time, b.employee_id
)
"""


PG_QUALITY_SCORE = (
    "CASE WHEN problem_count > 0 "
    "THEN GREATEST(0, 100 - max_score * 6 - GREATEST(problem_count - 1, 0) * 4) "
    "ELSE 100 END"
)


def _quality_dynamics_python(records: list[dict], period: Period) -> dict:
    buckets: dict[datetime, dict[str, Any]] = defaultdict(
        lambda: {"analyzed": 0, "quality_sum": 0, "problem": 0, "critical": 0}
    )
    for record in records:
        key = _to_bucket_key(record["start_time"], period.bucket_unit)
        if key not in set(period.keys):
            continue
        bucket = buckets[key]
        bucket["analyzed"] += 1
        bucket["quality_sum"] += record["quality_score"]
        if record["is_problem"]:
            bucket["problem"] += 1
        if record["max_score"] >= 9:
            bucket["critical"] += 1
    avg_quality: dict[datetime, Any] = {}
    problem_pct: dict[datetime, Any] = {}
    critical_pct: dict[datetime, Any] = {}
    for key in period.keys:
        bucket = buckets.get(key)
        if not bucket or not bucket["analyzed"]:
            avg_quality[key] = None
            problem_pct[key] = None
            critical_pct[key] = None
            continue
        avg_quality[key] = round(bucket["quality_sum"] / bucket["analyzed"], 1)
        problem_pct[key] = _pct(bucket["problem"], bucket["analyzed"])
        critical_pct[key] = _pct(bucket["critical"], bucket["analyzed"])
    return {
        "chart": "line",
        "data": {
            "categories": period.labels,
            "series": [
                {
                    "key": "avg_quality",
                    "name": "Average quality",
                    "data": _series_from_map(period, avg_quality),
                },
                {
                    "key": "problem_pct",
                    "name": "Problem calls share",
                    "unit": "pct",
                    "data": _series_from_map(period, problem_pct),
                },
                {
                    "key": "critical_pct",
                    "name": "Critical calls share",
                    "unit": "pct",
                    "data": _series_from_map(period, critical_pct),
                },
            ],
        },
    }


def _quality_severity_python(records: list[dict]) -> dict:
    counts = Counter(record["severity"] for record in records)
    items = [
        {
            "key": f"Severity {severity}",
            "name": severity,
            "value": int(counts.get(severity, 0)),
        }
        for severity in SEVERITY_KEYS
    ]
    return {"chart": "pie", "data": {"items": items}}


def _quality_top_tags_python(records: list[dict]) -> dict:
    counts: Counter[tuple[int, str]] = Counter()
    for record in records:
        for tag in record["negative_tags"]:
            counts[(tag["id"], tag["name"])] += 1
    top = sorted(counts.items(), key=lambda item: item[1], reverse=True)[:MAX_TOP_ITEMS]
    return {
        "chart": "bar",
        "data": {
            "categories": [name for (_id, name), _count in top],
            "horizontal": True,
            "series": [
                {
                    "key": "calls",
                    "name": "Calls",
                    "data": [int(count) for _key, count in top],
                }
            ],
        },
    }


def _quality_employees_python(session: Session, records: list[dict]) -> dict:
    grouped: dict[int, dict[str, Any]] = defaultdict(
        lambda: {"analyzed": 0, "quality_sum": 0, "problem": 0}
    )
    for record in records:
        employee_id = record["employee_id"]
        if employee_id is None:
            continue
        bucket = grouped[int(employee_id)]
        bucket["analyzed"] += 1
        bucket["quality_sum"] += record["quality_score"]
        if record["is_problem"]:
            bucket["problem"] += 1
    top = sorted(
        grouped.items(), key=lambda item: item[1]["analyzed"], reverse=True
    )[:MAX_TOP_ITEMS]
    names = _employee_names(session, [employee_id for employee_id, _ in top])
    return {
        "chart": "bar",
        "data": {
            "categories": [names.get(employee_id, f"#{employee_id}") for employee_id, _ in top],
            "series": [
                {
                    "key": "avg_quality",
                    "name": "Average quality",
                    "data": [
                        round(values["quality_sum"] / values["analyzed"], 1)
                        if values["analyzed"]
                        else None
                        for _employee_id, values in top
                    ],
                },
                {
                    "key": "problem_pct",
                    "name": "Problem calls share",
                    "unit": "pct",
                    "data": [_pct(values["problem"], values["analyzed"]) for _id, values in top],
                },
            ],
        },
    }


def _quality_pg_query(session: Session, conditions: list, period: Period, sql: str) -> list:
    cte = _pg_quality_cte(session, conditions, period)
    return session.execute(text(cte + sql)).all()


def _quality_dynamics(session: Session, conditions: list, period: Period, _config: dict) -> dict:
    if _dialect_name(session) != "postgresql":
        records = _quality_records_python(session, conditions, period)
        return _quality_dynamics_python(records, period)
    unit = _sql_bucket_unit(period.bucket_unit)
    try:
        rows = _quality_pg_query(
            session,
            conditions,
            period,
            f"""
SELECT date_trunc('{unit}', start_time) AS bucket,
       COUNT(*) AS analyzed,
       AVG({PG_QUALITY_SCORE}) AS avg_quality,
       SUM(CASE WHEN problem_count > 0 THEN 1 ELSE 0 END) AS problem,
       SUM(CASE WHEN max_score >= 9 THEN 1 ELSE 0 END) AS critical
FROM per_call
GROUP BY 1
ORDER BY 1
""",
        )
    except Exception as exc:  # noqa: BLE001 - откат к совместимому расчёту
        logger.warning("SQL-агрегация качества недоступна, fallback: %s", exc)
        session.rollback()
        return _quality_dynamics_python(
            _quality_records_python(session, conditions, period), period
        )
    avg_quality: dict[datetime, Any] = {key: None for key in period.keys}
    problem_pct: dict[datetime, Any] = {key: None for key in period.keys}
    critical_pct: dict[datetime, Any] = {key: None for key in period.keys}
    for bucket, analyzed, avg_value, problem, critical in rows:
        key = _to_bucket_key(bucket, period.bucket_unit)
        if key not in avg_quality:
            continue
        analyzed = int(analyzed or 0)
        if not analyzed:
            continue
        avg_quality[key] = _avg(avg_value)
        problem_pct[key] = _pct(int(problem or 0), analyzed)
        critical_pct[key] = _pct(int(critical or 0), analyzed)
    return {
        "chart": "line",
        "data": {
            "categories": period.labels,
            "series": [
                {
                    "key": "avg_quality",
                    "name": "Average quality",
                    "data": _series_from_map(period, avg_quality),
                },
                {
                    "key": "problem_pct",
                    "name": "Problem calls share",
                    "unit": "pct",
                    "data": _series_from_map(period, problem_pct),
                },
                {
                    "key": "critical_pct",
                    "name": "Critical calls share",
                    "unit": "pct",
                    "data": _series_from_map(period, critical_pct),
                },
            ],
        },
    }


def _quality_severity(session: Session, conditions: list, period: Period, _config: dict) -> dict:
    if _dialect_name(session) != "postgresql":
        return _quality_severity_python(_quality_records_python(session, conditions, period))
    try:
        rows = _quality_pg_query(
            session,
            conditions,
            period,
            """
SELECT CASE
           WHEN problem_count = 0 AND has_positive = 1 THEN 'positive'
           WHEN problem_count = 0 THEN 'none'
           WHEN max_score <= 3 THEN 'low'
           WHEN max_score <= 5 THEN 'medium'
           WHEN max_score <= 8 THEN 'high'
           ELSE 'critical'
       END AS severity,
       COUNT(*) AS calls
FROM per_call
GROUP BY 1
""",
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("SQL-агрегация уровней недоступна, fallback: %s", exc)
        session.rollback()
        return _quality_severity_python(_quality_records_python(session, conditions, period))
    counts = {severity: int(count or 0) for severity, count in rows}
    items = [
        {
            "key": f"Severity {severity}",
            "name": severity,
            "value": counts.get(severity, 0),
        }
        for severity in SEVERITY_KEYS
    ]
    return {"chart": "pie", "data": {"items": items}}


def _quality_top_tags(session: Session, conditions: list, period: Period, _config: dict) -> dict:
    if _dialect_name(session) != "postgresql":
        return _quality_top_tags_python(_quality_records_python(session, conditions, period))
    try:
        rows = _quality_pg_query(
            session,
            conditions,
            period,
            """
SELECT dictionary_id, name, MAX(score) AS score, COUNT(DISTINCT id) AS calls
FROM tag_rows
WHERE tag_type IN ('operator', 'both') AND score > 0
GROUP BY dictionary_id, name
ORDER BY calls DESC
LIMIT 10
""",
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("SQL-агрегация тегов недоступна, fallback: %s", exc)
        session.rollback()
        return _quality_top_tags_python(_quality_records_python(session, conditions, period))
    return {
        "chart": "bar",
        "data": {
            "categories": [row[1] or f"#{row[0]}" for row in rows],
            "horizontal": True,
            "series": [
                {
                    "key": "calls",
                    "name": "Calls",
                    "data": [int(row[3] or 0) for row in rows],
                }
            ],
        },
    }


def _quality_employees(session: Session, conditions: list, period: Period, _config: dict) -> dict:
    if _dialect_name(session) != "postgresql":
        return _quality_employees_python(
            session, _quality_records_python(session, conditions, period)
        )
    try:
        rows = _quality_pg_query(
            session,
            conditions,
            period,
            f"""
SELECT employee_id,
       COUNT(*) AS analyzed,
       AVG({PG_QUALITY_SCORE}) AS avg_quality,
       SUM(CASE WHEN problem_count > 0 THEN 1 ELSE 0 END) AS problem
FROM per_call
WHERE employee_id IS NOT NULL
GROUP BY employee_id
ORDER BY analyzed DESC
LIMIT 10
""",
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("SQL-агрегация качества по сотрудникам недоступна, fallback: %s", exc)
        session.rollback()
        return _quality_employees_python(
            session, _quality_records_python(session, conditions, period)
        )
    employee_ids = [int(row[0]) for row in rows]
    names = _employee_names(session, employee_ids)
    return {
        "chart": "bar",
        "data": {
            "categories": [names.get(int(row[0]), f"#{row[0]}") for row in rows],
            "series": [
                {
                    "key": "avg_quality",
                    "name": "Average quality",
                    "data": [_avg(row[2]) for row in rows],
                },
                {
                    "key": "problem_pct",
                    "name": "Problem calls share",
                    "unit": "pct",
                    "data": [_pct(int(row[3] or 0), int(row[1] or 0)) for row in rows],
                },
            ],
        },
    }


# ---------------------------------------------------------------------------
# Покрытие данными
# ---------------------------------------------------------------------------


def _coverage_conditions() -> tuple:
    analyzed = or_(Call.analyze_finished.is_(True), Call.tags.is_not(None))
    recorded = Call.call_record_file.is_not(None)
    tagged = Call.tags.is_not(None)
    return analyzed, recorded, tagged


def _coverage_dynamics(session: Session, conditions: list, period: Period, _config: dict) -> dict:
    analyzed_cond, recorded_cond, tagged_cond = _coverage_conditions()
    expr = _bucket_expr(session, _sql_bucket_unit(period.bucket_unit))
    rows = session.exec(
        select(
            expr.label("bucket"),
            func.count(Call.id),
            func.sum(case((analyzed_cond, 1), else_=0)),
            func.sum(case((recorded_cond, 1), else_=0)),
            func.sum(case((tagged_cond, 1), else_=0)),
        )
        .where(*conditions, *_time_conditions(period))
        .group_by(expr)
    ).all()
    totals = _empty_counts(period)
    analyzed: dict[datetime, int] = defaultdict(int)
    recorded: dict[datetime, int] = defaultdict(int)
    tagged: dict[datetime, int] = defaultdict(int)
    for bucket, total, analyzed_count, recorded_count, tagged_count in rows:
        key = _to_bucket_key(bucket, period.bucket_unit)
        if key not in totals:
            continue
        totals[key] += int(total or 0)
        analyzed[key] += int(analyzed_count or 0)
        recorded[key] += int(recorded_count or 0)
        tagged[key] += int(tagged_count or 0)
    analyzed_pct: dict[datetime, Any] = {}
    recorded_pct: dict[datetime, Any] = {}
    tagged_pct: dict[datetime, Any] = {}
    for key in period.keys:
        total = totals[key]
        analyzed_pct[key] = _pct(analyzed[key], total)
        recorded_pct[key] = _pct(recorded[key], total)
        tagged_pct[key] = _pct(tagged[key], total)
    return {
        "chart": "line",
        "data": {
            "categories": period.labels,
            "series": [
                {
                    "key": "analyzed_pct",
                    "name": "Analyzed share",
                    "unit": "pct",
                    "data": _series_from_map(period, analyzed_pct),
                },
                {
                    "key": "recorded_pct",
                    "name": "Recorded share",
                    "unit": "pct",
                    "data": _series_from_map(period, recorded_pct),
                },
                {
                    "key": "tagged_pct",
                    "name": "Tagged share",
                    "unit": "pct",
                    "data": _series_from_map(period, tagged_pct),
                },
            ],
        },
    }


def _coverage_summary(session: Session, conditions: list, period: Period, _config: dict) -> dict:
    analyzed_cond, recorded_cond, tagged_cond = _coverage_conditions()
    row = session.exec(
        select(
            func.count(Call.id),
            func.sum(case((analyzed_cond, 1), else_=0)),
            func.sum(case((recorded_cond, 1), else_=0)),
            func.sum(case((tagged_cond, 1), else_=0)),
        ).where(*conditions, *_time_conditions(period))
    ).one()
    total = int(row[0] or 0)
    analyzed = int(row[1] or 0)
    recorded = int(row[2] or 0)
    tagged = int(row[3] or 0)
    items = [
        {
            "key": "analyzed_pct",
            "label": "Analyzed share",
            "value": _pct(analyzed, total) or 0,
            "unit": "pct",
        },
        {
            "key": "recorded_pct",
            "label": "Recorded share",
            "value": _pct(recorded, total) or 0,
            "unit": "pct",
        },
        {
            "key": "tagged_pct",
            "label": "Tagged share",
            "value": _pct(tagged, total) or 0,
            "unit": "pct",
        },
        {"key": "total_calls", "label": "Total calls", "value": total},
    ]
    return {"chart": "kpi", "data": {"items": items}}


BUILDERS = {
    "calls_dynamics": _calls_dynamics,
    "calls_status": _calls_status,
    "calls_direction": _calls_direction,
    "calls_by_hour": _calls_by_hour,
    "calls_by_weekday": _calls_by_weekday,
    "calls_heatmap": _calls_heatmap,
    "calls_duration": _calls_duration,
    "calls_kpi": _calls_kpi,
    "quality_dynamics": _quality_dynamics,
    "quality_severity": _quality_severity,
    "quality_top_tags": _quality_top_tags,
    "quality_employees": _quality_employees,
    "lost_dynamics": _lost_dynamics,
    "lost_reasons": _lost_reasons,
    "lost_kpi": _lost_kpi,
    "employees_load": _employees_load,
    "employees_duration": _employees_duration,
    "coverage_dynamics": _coverage_dynamics,
    "coverage_summary": _coverage_summary,
}


def widget_catalog() -> list[dict]:
    return CATALOG


def validate_widget_type(widget_type: Any) -> str:
    key = str(widget_type or "")
    if key not in WIDGET_TYPES:
        raise ValueError("Неизвестный тип графика")
    return key


def build_widget_data(session: Session, user: User, config: dict) -> dict:
    search: Search = get_search(session, user, config.get("search_id"))
    widget_type = validate_widget_type(config.get("widget_type"))
    period = resolve_period(config.get("period_preset") or "day", config.get("period_days"))
    conditions = build_call_conditions(session, search, {})
    result = BUILDERS[widget_type](session, conditions, period, config)
    return {
        "chart": result.get("chart") or WIDGET_TYPES[widget_type]["chart"],
        "data": result["data"],
        "meta": {
            "search_id": search.id,
            "search_name": search.name,
            "widget_type": widget_type,
            "period_preset": period.preset,
            "period_days": period.days,
            "bucket": period.bucket_unit,
            "from": period.from_dt.strftime("%d.%m.%Y %H:%M"),
            "to": period.to_dt.strftime("%d.%m.%Y %H:%M"),
            "points": len(period.keys),
            "generated_at": datetime.now().strftime("%d.%m.%Y %H:%M:%S"),
        },
    }
