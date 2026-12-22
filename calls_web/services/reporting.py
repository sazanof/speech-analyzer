"""Построение отчётов для руководителей.

Все отчёты строятся строго в рамках выбранной поисковой модели: используются
те же фильтры, что и у списка звонков. Поэтому «менеджер» в отчёте — это
сотрудник из поисковой модели, а не пользователь с доступом в систему.

Проблемность звонка считается по тегам словарей:
* ``problem_score = 0`` — положительный тег (приветствие, название компании);
* ``problem_score = 1..3`` — низкий уровень;
* ``problem_score = 4..5`` — средний уровень;
* ``problem_score = 6..8`` — высокий уровень;
* ``problem_score = 9..10`` — критичный уровень.

Итоговый балл звонка (0..100) — это 100 минус штраф за негативные теги
оператора. Штраф зависит от максимального уровня и количества тегов.
Формула намеренно простая и объяснимая, чтобы руководитель понимал,
откуда взялась цифра.
"""

from __future__ import annotations

import logging
from collections import Counter, defaultdict
from datetime import datetime
from statistics import mean
from typing import Any, Iterable, Optional

from sqlalchemy import text
from sqlmodel import Session, select

from calls_web.models import Call, Employee, Search, User
from calls_web.services.calls import get_calls, parse_date

logger = logging.getLogger(__name__)

# Минимальная выборка, при которой рейтинг сотрудника считается показательным.
MIN_ANALYZED_CALLS = 10

SEVERITY_KEYS = ("positive", "none", "low", "medium", "high", "critical")


def _is_lost(call: Call) -> bool:
    """Потеря — только неотвеченный входящий; неудачные исходящие не считаем."""
    return call.call_status == "lost" and call.direction == "in"


def _pct(part: int | float, total: int | float) -> float:
    if not total:
        return 0.0
    return round(float(part) / float(total) * 100, 1)


def _safe_int(value: Any) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _avg(values: Iterable[int | float]) -> Optional[float]:
    items = [item for item in values if item is not None]
    if not items:
        return None
    return round(float(mean(items)), 2)


def _period_bounds(payload: dict) -> tuple[Optional[datetime], Optional[datetime]]:
    range_value = payload.get("range") or []
    if len(range_value) != 2:
        return None, None
    return parse_date(range_value[0]), parse_date(range_value[1], end_of_day=True)


def _fmt_period(value: Optional[datetime]) -> Optional[str]:
    return value.strftime("%d.%m.%Y") if value else None


def _load_dictionary_meta(session: Session) -> tuple[dict[int, dict], bool]:
    """Загружает problem_score словарей. В тестах таблицы может не быть."""
    try:
        rows = session.execute(
            text("SELECT id, name, type, problem_score FROM dictionaries")
        ).all()
    except Exception as exc:  # noqa: BLE001 - отчёт не должен падать из-за словарей
        logger.warning("Не удалось загрузить словари для отчёта: %s", exc)
        session.rollback()
        return {}, False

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
    return result, True


def _tag_meta(raw: dict, dictionaries: dict[int, dict]) -> dict:
    dictionary_id = _safe_int(raw.get("dictionary_id"))
    meta = dictionaries.get(dictionary_id, {}) if dictionary_id else {}
    # Актуальная оценка словаря важнее снимка в теге: если руководитель
    # поменял problem_score, отчёт должен пересчитаться без переанализа.
    if dictionary_id and dictionary_id in dictionaries:
        score = _safe_int(meta.get("problem_score"))
    else:
        score = _safe_int(raw.get("problem_score"))
    return {
        "id": dictionary_id or 0,
        "name": meta.get("name") or raw.get("dictionary_name") or f"#{dictionary_id}",
        "type": meta.get("type") or raw.get("dictionary_type") or "both",
        "score": score,
        "color": raw.get("dictionary_color"),
    }


def _is_operator_type(value: str) -> bool:
    return value in ("operator", "both")


def _is_client_type(value: str) -> bool:
    return value in ("client", "both")


def _severity_key(score: Optional[int]) -> str:
    if score is None:
        return "unscored"
    if score <= 0:
        return "positive"
    if score <= 3:
        return "low"
    if score <= 5:
        return "medium"
    if score <= 8:
        return "high"
    return "critical"


def _tag_kind(score: Optional[int]) -> str:
    if score is None:
        return "unscored"
    if score <= 0:
        return "positive"
    return "negative"


def _is_analyzed(call: Call) -> bool:
    # Старые звонки могли получить теги до того, как появился analyze_finished.
    return bool(call.analyze_finished or call.tags)


def _quality_of_call(call: Call, dictionaries: dict[int, dict]) -> dict:
    operator_tags: list[dict] = []
    client_tags: list[dict] = []
    for raw in call.tags or []:
        if not isinstance(raw, dict):
            continue
        tag = _tag_meta(raw, dictionaries)
        if _is_operator_type(tag["type"]):
            operator_tags.append(tag)
        if _is_client_type(tag["type"]):
            client_tags.append(tag)

    negative = [tag for tag in operator_tags if tag["score"] is not None and tag["score"] > 0]
    positive = [tag for tag in operator_tags if tag["score"] == 0]
    max_score = max((tag["score"] for tag in negative), default=0)
    problem_count = len(negative)
    # Один тег даёт штраф 6 * уровень, каждый следующий — ещё 4.
    penalty = max_score * 6 + max(0, problem_count - 1) * 4
    quality_score = max(0, 100 - penalty) if problem_count else 100
    return {
        "operator_tags": operator_tags,
        "client_tags": client_tags,
        "negative": negative,
        "positive": positive,
        "max_score": max_score,
        "problem_count": problem_count,
        "problem_points": sum(tag["score"] for tag in negative),
        "quality_score": quality_score,
        "severity": _severity_key(max_score) if problem_count else (
            "positive" if positive else "none"
        ),
        "is_problem": problem_count > 0,
    }


def _catalog(calls: list[Call], dictionaries: dict[int, dict]) -> dict[int, dict]:
    result: dict[int, dict] = dict(dictionaries)
    for call in calls:
        for raw in call.tags or []:
            if not isinstance(raw, dict):
                continue
            tag = _tag_meta(raw, dictionaries)
            if tag["id"]:
                result.setdefault(tag["id"], tag)
    return result


def _employee_for_call(
    call: Call,
    by_id: dict[int, Employee],
    by_external: dict[int, Employee],
) -> Optional[Employee]:
    if call.employee_id and call.employee_id in by_id:
        return by_id[call.employee_id]
    for value in call.employee_ids or []:
        external_id = _safe_int(value)
        employee = by_external.get(external_id) if external_id is not None else None
        if employee is not None:
            return employee
    return None


def _employee_name(employee: Optional[Employee]) -> str:
    if employee is None:
        return "Без сотрудника"
    parts = [employee.full_name, employee.first_name, employee.last_name]
    for value in parts:
        if value:
            return str(value)
    return employee.login or f"Сотрудник #{employee.id}"


def _load_employees(
    session: Session,
    calls: list[Call],
    search: Search,
) -> tuple[dict[int, Employee], dict[int, Employee], dict[int, User]]:
    employee_ids: set[int] = set()
    external_ids: set[int] = set()
    for call in calls:
        call_employee_id = _safe_int(call.employee_id)
        if call_employee_id is not None:
            employee_ids.add(call_employee_id)
        for value in call.employee_ids or []:
            external_id = _safe_int(value)
            if external_id is not None:
                external_ids.add(external_id)
    for value in search.employees or []:
        selected_id = _safe_int(value)
        if selected_id is not None:
            employee_ids.add(selected_id)

    employees: list[Employee] = []
    if employee_ids:
        employees.extend(
            session.exec(select(Employee).where(Employee.id.in_(employee_ids))).all()
        )
    if external_ids:
        employees.extend(
            session.exec(
                select(Employee).where(Employee.employee_id.in_(external_ids))
            ).all()
        )

    by_id: dict[int, Employee] = {}
    by_external: dict[int, Employee] = {}
    for employee in employees:
        by_id[employee.id] = employee
        external_id = _safe_int(employee.employee_id)
        if external_id is not None:
            by_external[external_id] = employee

    user_ids = {employee.user_id for employee in employees if employee.user_id}
    users = (
        session.exec(select(User).where(User.id.in_(user_ids))).all()
        if user_ids
        else []
    )
    return by_id, by_external, {user.id: user for user in users}


def _prepare(session: Session, user: User, payload: dict) -> dict:
    query_payload = {**payload, "page": 1, "limit": 100000}
    calls, search, query_total = get_calls(session, user, query_payload)
    dictionaries, dictionary_available = _load_dictionary_meta(session)
    by_id, by_external, users = _load_employees(session, calls, search)
    catalog = _catalog(calls, dictionaries)

    evaluations = []
    for call in calls:
        employee = _employee_for_call(call, by_id, by_external)
        evaluations.append(
            {
                "call": call,
                "quality": _quality_of_call(call, dictionaries),
                "employee": employee,
                "user": users.get(employee.user_id) if employee and employee.user_id else None,
            }
        )

    return {
        "calls": calls,
        "query_total": query_total,
        "search": search,
        "dictionaries": dictionaries,
        "dictionary_available": dictionary_available,
        "employees_by_id": by_id,
        "employees_by_external": by_external,
        "users": users,
        "catalog": catalog,
        "evaluations": evaluations,
    }


def _empty_acc(employee: Optional[Employee], user: Optional[User]) -> dict:
    return {
        "id": employee.id if employee else None,
        "employee_id": employee.employee_id if employee else None,
        "name": _employee_name(employee),
        "login": employee.login if employee else None,
        "extension": employee.extension_number if employee else None,
        "department": user.department if user else None,
        "position": user.position if user else None,
        "calls_total": 0,
        "calls_analyzed": 0,
        "calls_scored": 0,
        "calls_with_speech": 0,
        "calls_with_tags": 0,
        "problem_calls": 0,
        "critical_calls": 0,
        "high_calls": 0,
        "medium_calls": 0,
        "low_calls": 0,
        "positive_calls": 0,
        "quality_sum": 0,
        "max_score_sum": 0,
        "points_sum": 0,
        "incoming": 0,
        "outgoing": 0,
        "received": 0,
        "lost": 0,
        "unique_lost": 0,
        "recorded": 0,
        "wait_sum": 0,
        "wait_count": 0,
        "talk_sum": 0,
        "talk_count": 0,
        "total_sum": 0,
        "total_count": 0,
        "negative_counts": Counter(),
        "positive_counts": Counter(),
        "client_counts": Counter(),
    }


def _accumulate(prepared: dict) -> dict:
    accs: dict[Optional[int], dict] = {}

    # Сотрудники, явно выбранные в поисковой модели, должны быть в отчёте
    # даже без звонков — иначе руководитель не увидит новичка или отпуск.
    for employee_id in prepared["search"].employees or []:
        employee = prepared["employees_by_id"].get(_safe_int(employee_id))
        if employee is not None:
            user = prepared["users"].get(employee.user_id) if employee.user_id else None
            accs.setdefault(employee.id, _empty_acc(employee, user))

    for item in prepared["evaluations"]:
        call: Call = item["call"]
        quality: dict = item["quality"]
        employee: Optional[Employee] = item["employee"]
        key = employee.id if employee else None
        acc = accs.setdefault(key, _empty_acc(employee, item["user"]))

        acc["calls_total"] += 1
        if call.speech_id:
            acc["calls_with_speech"] += 1
        if call.call_record_file:
            acc["recorded"] += 1
        if call.direction == "in":
            acc["incoming"] += 1
        elif call.direction == "out":
            acc["outgoing"] += 1
        if call.call_status == "received":
            acc["received"] += 1
        elif _is_lost(call):
            acc["lost"] += 1
        if _is_lost(call) and call.is_unique:
            acc["unique_lost"] += 1
        if call.wait_time_duration is not None:
            acc["wait_sum"] += call.wait_time_duration
            acc["wait_count"] += 1
        if call.talk_time_duration is not None:
            acc["talk_sum"] += call.talk_time_duration
            acc["talk_count"] += 1
        if call.total_time_duration is not None:
            acc["total_sum"] += call.total_time_duration
            acc["total_count"] += 1

        if not _is_analyzed(call):
            continue

        acc["calls_analyzed"] += 1
        if call.tags:
            acc["calls_with_tags"] += 1
        if any(tag["score"] is not None for tag in quality["operator_tags"]):
            acc["calls_scored"] += 1
        if quality["is_problem"]:
            acc["problem_calls"] += 1
            if quality["max_score"] >= 9:
                acc["critical_calls"] += 1
            elif quality["max_score"] >= 6:
                acc["high_calls"] += 1
            elif quality["max_score"] >= 4:
                acc["medium_calls"] += 1
            else:
                acc["low_calls"] += 1
        if quality["positive"]:
            acc["positive_calls"] += 1
        if any(tag["score"] is not None for tag in quality["operator_tags"]):
            acc["quality_sum"] += quality["quality_score"]
            acc["max_score_sum"] += quality["max_score"]
            acc["points_sum"] += quality["problem_points"]
        for tag in quality["negative"]:
            acc["negative_counts"][tag["id"]] += 1
        for tag in quality["positive"]:
            acc["positive_counts"][tag["id"]] += 1
        for tag in quality["client_tags"]:
            if tag["score"] is not None and tag["score"] > 0:
                acc["client_counts"][tag["id"]] += 1

    return accs


def _top_tags(
    counter: Counter,
    catalog: dict[int, dict],
    analyzed: int,
    limit: int = 3,
) -> list[dict]:
    result = []
    for tag_id, count in counter.most_common(limit):
        tag = catalog.get(tag_id, {"id": tag_id, "name": f"#{tag_id}", "score": None})
        result.append(
            {
                "id": tag_id,
                "name": tag.get("name"),
                "score": tag.get("score"),
                "count": count,
                "pct": _pct(count, analyzed),
            }
        )
    return result


def _finalize_manager(acc: dict, catalog: dict[int, dict]) -> dict:
    analyzed = acc["calls_analyzed"]
    scored = acc["calls_scored"]
    results = {
        "id": acc["id"],
        "employee_id": acc["employee_id"],
        "name": acc["name"],
        "login": acc["login"],
        "extension": acc["extension"],
        "department": acc["department"],
        "position": acc["position"],
        "calls_total": acc["calls_total"],
        "calls_analyzed": analyzed,
        "calls_scored": scored,
        "scored_pct": _pct(scored, analyzed),
        "calls_with_speech": acc["calls_with_speech"],
        "speech_pct": _pct(acc["calls_with_speech"], acc["calls_total"]),
        "calls_with_tags": acc["calls_with_tags"],
        "with_tags_pct": _pct(acc["calls_with_tags"], analyzed),
        "coverage_pct": _pct(analyzed, acc["calls_total"]),
        "problem_calls": acc["problem_calls"],
        "problem_pct": _pct(acc["problem_calls"], scored),
        "critical_calls": acc["critical_calls"],
        "critical_pct": _pct(acc["critical_calls"], scored),
        "high_calls": acc["high_calls"],
        "high_pct": _pct(acc["high_calls"], scored),
        "medium_calls": acc["medium_calls"],
        "medium_pct": _pct(acc["medium_calls"], scored),
        "low_calls": acc["low_calls"],
        "low_pct": _pct(acc["low_calls"], scored),
        "positive_calls": acc["positive_calls"],
        "positive_pct": _pct(acc["positive_calls"], scored),
        "avg_quality": round(acc["quality_sum"] / scored, 1) if scored else None,
        "avg_problem_score": round(acc["max_score_sum"] / scored, 2) if scored else None,
        "avg_problem_points": round(acc["points_sum"] / scored, 2) if scored else None,
        "incoming": acc["incoming"],
        "outgoing": acc["outgoing"],
        "received": acc["received"],
        "lost": acc["lost"],
        "lost_pct": _pct(acc["lost"], acc["incoming"]),
        "unique_lost": acc["unique_lost"],
        "recorded": acc["recorded"],
        "recorded_pct": _pct(acc["recorded"], acc["calls_total"]),
        "avg_wait": round(acc["wait_sum"] / acc["wait_count"], 1) if acc["wait_count"] else None,
        "avg_talk": round(acc["talk_sum"] / acc["talk_count"], 1) if acc["talk_count"] else None,
        "avg_total": round(acc["total_sum"] / acc["total_count"], 1) if acc["total_count"] else None,
        "top_tags": _top_tags(acc["negative_counts"], catalog, analyzed),
        "top_positive": _top_tags(acc["positive_counts"], catalog, analyzed, 2),
        "top_client": _top_tags(acc["client_counts"], catalog, analyzed, 2),
        "sample_ok": scored >= MIN_ANALYZED_CALLS,
    }
    return results


def _finalize_managers(accs: dict[Optional[int], dict], catalog: dict[int, dict]) -> list[dict]:
    managers = [_finalize_manager(acc, catalog) for acc in accs.values()]
    ranked = sorted(
        [item for item in managers if item["sample_ok"] and item["avg_quality"] is not None],
        key=lambda item: (-item["avg_quality"], -item["calls_analyzed"]),
    )
    for index, item in enumerate(ranked, start=1):
        item["rank"] = index
    for item in managers:
        item.setdefault("rank", None)
    # Наверх — те, у кого больше доля проблемных звонков.
    managers.sort(
        key=lambda item: (
            -item["problem_pct"],
            -item["calls_analyzed"],
            item["name"] or "",
        )
    )
    return managers


def _quality_summary(accs: dict[Optional[int], dict], calls: list[Call]) -> dict:
    total = len(calls)
    analyzed = sum(acc["calls_analyzed"] for acc in accs.values())
    scored = sum(acc["calls_scored"] for acc in accs.values())
    with_speech = sum(acc["calls_with_speech"] for acc in accs.values())
    with_tags = sum(acc["calls_with_tags"] for acc in accs.values())
    problem = sum(acc["problem_calls"] for acc in accs.values())
    critical = sum(acc["critical_calls"] for acc in accs.values())
    high = sum(acc["high_calls"] for acc in accs.values())
    medium = sum(acc["medium_calls"] for acc in accs.values())
    low = sum(acc["low_calls"] for acc in accs.values())
    positive = sum(acc["positive_calls"] for acc in accs.values())
    quality_sum = sum(acc["quality_sum"] for acc in accs.values())
    max_score_sum = sum(acc["max_score_sum"] for acc in accs.values())
    points_sum = sum(acc["points_sum"] for acc in accs.values())
    departments = sorted(
        {
            acc["department"]
            for acc in accs.values()
            if acc["department"] and acc["calls_total"]
        }
    )
    return {
        "calls_total": total,
        "calls_analyzed": analyzed,
        "calls_scored": scored,
        "scored_pct": _pct(scored, analyzed),
        "coverage_pct": _pct(analyzed, total),
        "calls_with_speech": with_speech,
        "speech_pct": _pct(with_speech, total),
        "calls_with_tags": with_tags,
        "with_tags_pct": _pct(with_tags, analyzed),
        "problem_calls": problem,
        "problem_pct": _pct(problem, scored),
        "critical_calls": critical,
        "critical_pct": _pct(critical, scored),
        "high_calls": high,
        "high_pct": _pct(high, scored),
        "medium_calls": medium,
        "medium_pct": _pct(medium, scored),
        "low_calls": low,
        "low_pct": _pct(low, scored),
        "positive_calls": positive,
        "positive_pct": _pct(positive, scored),
        "avg_quality": round(quality_sum / scored, 1) if scored else None,
        "avg_problem_score": round(max_score_sum / scored, 2) if scored else None,
        "avg_problem_points": round(points_sum / scored, 2) if scored else None,
        "managers_count": len(
            [acc for acc in accs.values() if acc["id"] is not None and acc["calls_total"]]
        ),
        "unassigned_calls": sum(
            acc["calls_total"] for key, acc in accs.items() if key is None
        ),
        "departments": departments,
    }


def _tag_stats(
    prepared: dict,
    include_client: bool = False,
    only_kind: Optional[str] = None,
) -> list[dict]:
    stats: dict[int, dict] = {}
    analyzed = 0
    for item in prepared["evaluations"]:
        call: Call = item["call"]
        if not _is_analyzed(call):
            continue
        analyzed += 1
        quality = item["quality"]
        employee: Optional[Employee] = item["employee"]
        tags = list(quality["operator_tags"])
        if include_client:
            tags.extend(quality["client_tags"])
        seen: set[int] = set()
        for tag in tags:
            if tag["id"] in seen:
                continue
            seen.add(tag["id"])
            kind = _tag_kind(tag["score"])
            if only_kind and kind != only_kind:
                continue
            row = stats.setdefault(
                tag["id"],
                {
                    "id": tag["id"],
                    "name": tag["name"],
                    "type": tag["type"],
                    "score": tag["score"],
                    "kind": kind,
                    "severity": _severity_key(tag["score"]),
                    "color": tag["color"],
                    "calls": 0,
                    "managers": set(),
                },
            )
            row["calls"] += 1
            if employee is not None:
                row["managers"].add(employee.id)

    result = []
    for row in stats.values():
        row["managers"] = len(row["managers"])
        row["pct"] = _pct(row["calls"], analyzed)
        result.append(row)
    result.sort(key=lambda item: (-item["calls"], item["name"] or ""))
    return result


def _severity_stats(prepared: dict) -> list[dict]:
    counts = Counter()
    analyzed = 0
    for item in prepared["evaluations"]:
        call: Call = item["call"]
        if not _is_analyzed(call):
            continue
        analyzed += 1
        quality = item["quality"]
        if quality["is_problem"]:
            counts[_severity_key(quality["max_score"])] += 1
        elif quality["positive"]:
            counts["positive"] += 1
        else:
            counts["none"] += 1
    return [
        {"key": key, "count": counts[key], "pct": _pct(counts[key], analyzed)}
        for key in SEVERITY_KEYS
    ]


def _bucket_key(value: datetime, granularity: str) -> str:
    if granularity == "week":
        iso = value.isocalendar()
        return f"{iso.year}-W{iso.week:02d}"
    return value.strftime("%Y-%m-%d")


def _dynamics(prepared: dict, accs: dict[Optional[int], dict], granularity: str) -> dict:
    buckets: dict[str, dict] = {}
    manager_buckets: dict[int, dict[str, dict]] = defaultdict(dict)

    for item in prepared["evaluations"]:
        call: Call = item["call"]
        if not _is_analyzed(call) or call.start_time is None:
            continue
        quality = item["quality"]
        key = _bucket_key(call.start_time, granularity)
        bucket = buckets.setdefault(
            key, {"analyzed": 0, "quality_sum": 0, "problem": 0, "critical": 0}
        )
        bucket["analyzed"] += 1
        bucket["quality_sum"] += quality["quality_score"]
        if quality["is_problem"]:
            bucket["problem"] += 1
        if quality["max_score"] >= 9:
            bucket["critical"] += 1

        employee: Optional[Employee] = item["employee"]
        if employee is not None:
            mb = manager_buckets[employee.id].setdefault(
                key, {"analyzed": 0, "problem": 0}
            )
            mb["analyzed"] += 1
            if quality["is_problem"]:
                mb["problem"] += 1

    dates = sorted(buckets)
    series = [
        {
            "key": "avg_quality",
            "data": [
                round(buckets[date]["quality_sum"] / buckets[date]["analyzed"], 1)
                if buckets[date]["analyzed"]
                else None
                for date in dates
            ],
        },
        {
            "key": "problem_pct",
            "data": [
                _pct(buckets[date]["problem"], buckets[date]["analyzed"])
                if buckets[date]["analyzed"]
                else None
                for date in dates
            ],
        },
        {
            "key": "critical_pct",
            "data": [
                _pct(buckets[date]["critical"], buckets[date]["analyzed"])
                if buckets[date]["analyzed"]
                else None
                for date in dates
            ],
        },
    ]

    top_managers = sorted(
        [acc for acc in accs.values() if acc["id"] is not None and acc["calls_analyzed"]],
        key=lambda acc: -acc["calls_analyzed"],
    )[:5]
    manager_series = []
    for acc in top_managers:
        values = []
        for date in dates:
            bucket = manager_buckets.get(acc["id"], {}).get(date)
            values.append(
                _pct(bucket["problem"], bucket["analyzed"])
                if bucket and bucket["analyzed"]
                else None
            )
        manager_series.append({"id": acc["id"], "name": acc["name"], "data": values})

    return {
        "dates": dates,
        "series": series,
        "counts": [buckets[date]["analyzed"] for date in dates],
        "manager_series": manager_series,
    }


def _matrix(
    prepared: dict,
    accs: dict[Optional[int], dict],
    managers: list[dict],
    tags: list[dict],
    limit_tags: int = 8,
    limit_managers: int = 20,
    kinds: tuple[str, ...] = ("negative",),
) -> dict:
    selected_tags = [
        tag for tag in tags if tag["kind"] in kinds
    ][:limit_tags]
    selected_managers = [
        manager
        for manager in managers
        if manager["calls_analyzed"] > 0 and manager["id"] is not None
    ][:limit_managers]
    cells = []
    for manager_index, manager in enumerate(selected_managers):
        acc = accs.get(manager["id"])
        if acc is None:
            continue
        for tag_index, tag in enumerate(selected_tags):
            counter = (
                acc["positive_counts"]
                if tag["kind"] == "positive"
                else acc["negative_counts"]
            )
            count = counter.get(tag["id"], 0)
            if count:
                cells.append(
                    [
                        tag_index,
                        manager_index,
                        count,
                        _pct(count, manager["calls_analyzed"]),
                    ]
                )
    return {
        "tags": [
            {"id": tag["id"], "name": tag["name"], "score": tag["score"]}
            for tag in selected_tags
        ],
        "managers": [
            {"id": manager["id"], "name": manager["name"]}
            for manager in selected_managers
        ],
        "cells": cells,
    }


def _base_meta(prepared: dict, payload: dict) -> dict:
    start, end = _period_bounds(payload)
    search: Search = prepared["search"]
    return {
        "search": {
            "id": search.id,
            "name": search.name,
            "description": search.description,
        },
        "period": {"from": _fmt_period(start), "to": _fmt_period(end)},
        "generated_at": datetime.now().strftime("%d.%m.%Y %H:%M:%S"),
        "calls_total": len(prepared["calls"]),
        "calls_in_scope": prepared["query_total"],
        "truncated": prepared["query_total"] > len(prepared["calls"]),
        "dictionary_source": "database" if prepared["dictionary_available"] else "tags",
    }


def build_quality_report(session: Session, user: User, payload: dict) -> dict:
    prepared = _prepare(session, user, payload)
    accs = _accumulate(prepared)
    catalog = prepared["catalog"]
    summary = _quality_summary(accs, prepared["calls"])
    managers = _finalize_managers(accs, catalog)
    tags = _tag_stats(prepared)
    client_tags = _tag_stats(prepared, include_client=True, only_kind="negative")
    # В клиентской статистике нужны только теги клиента, а не оператора.
    client_tags = [
        tag
        for tag in client_tags
        if tag["type"] == "client"
    ]
    severity = _severity_stats(prepared)
    dynamics = _dynamics(
        prepared, accs, str(payload.get("granularity") or "day")
    )
    matrix = _matrix(prepared, accs, managers, tags)
    return {
        "meta": _base_meta(prepared, payload),
        "summary": summary,
        "managers": managers,
        "tags": tags,
        "client_tags": client_tags,
        "severity": severity,
        "dynamics": dynamics,
        "matrix": matrix,
    }


def _tag_calls_by_name(tags: list[dict], patterns: tuple[str, ...]) -> dict:
    calls = 0
    for tag in tags:
        name = (tag.get("name") or "").lower()
        if any(pattern in name for pattern in patterns):
            calls += tag["calls"]
    return {"calls": calls}


def build_standards_report(session: Session, user: User, payload: dict) -> dict:
    prepared = _prepare(session, user, payload)
    accs = _accumulate(prepared)
    catalog = prepared["catalog"]
    summary = _quality_summary(accs, prepared["calls"])
    managers = _finalize_managers(accs, catalog)
    tags = _tag_stats(prepared)
    negative = [tag for tag in tags if tag["kind"] == "negative"]
    positive = [tag for tag in tags if tag["kind"] == "positive"]
    unscored = [tag for tag in tags if tag["kind"] == "unscored"]

    standards = [
        {
            "key": "greeting",
            "calls": _tag_calls_by_name(tags, ("приветств",))["calls"],
        },
        {
            "key": "company",
            "calls": _tag_calls_by_name(tags, ("названа компания", "название компании"))["calls"],
        },
        {
            "key": "farewell",
            "calls": _tag_calls_by_name(tags, ("прощани",))["calls"],
        },
        {
            "key": "profanity",
            "calls": _tag_calls_by_name(tags, ("ругательств", "мат"))["calls"],
        },
        {
            "key": "filler",
            "calls": _tag_calls_by_name(tags, ("слова-паразиты", "паразиты"))["calls"],
        },
        {
            "key": "vague",
            "calls": _tag_calls_by_name(tags, ("размытые",))["calls"],
        },
    ]
    analyzed = summary["calls_analyzed"]
    for item in standards:
        item["pct"] = _pct(item["calls"], analyzed)

    return {
        "meta": _base_meta(prepared, payload),
        "summary": {
            **summary,
            "tags_total": len(tags),
            "tags_positive": len(positive),
            "tags_negative": len(negative),
            "tags_unscored": len(unscored),
        },
        "standards": standards,
        "tags": tags,
        "managers": managers,
        "matrix": _matrix(
            prepared,
            accs,
            managers,
            tags,
            kinds=("positive", "negative"),
        ),
    }


def _workload_summary(calls: list[Call], analyzed: int) -> dict:
    total = len(calls)
    incoming = len([call for call in calls if call.direction == "in"])
    outgoing = len([call for call in calls if call.direction == "out"])
    received = len([call for call in calls if call.call_status == "received"])
    lost = len([call for call in calls if _is_lost(call)])
    unique_lost = len([call for call in calls if _is_lost(call) and call.is_unique])
    recorded = len([call for call in calls if call.call_record_file])
    waits = [call.wait_time_duration for call in calls if call.wait_time_duration is not None]
    talks = [call.talk_time_duration for call in calls if call.talk_time_duration is not None]
    totals = [call.total_time_duration for call in calls if call.total_time_duration is not None]
    return {
        "calls_total": total,
        "incoming": incoming,
        "outgoing": outgoing,
        "received": received,
        "lost": lost,
        "lost_pct": _pct(lost, incoming),
        "unique_lost": unique_lost,
        "unique_lost_pct": _pct(unique_lost, lost),
        "recorded": recorded,
        "recorded_pct": _pct(recorded, total),
        "calls_analyzed": analyzed,
        "analyzed_pct": _pct(analyzed, total),
        "avg_wait": _avg(waits),
        "avg_talk": _avg(talks),
        "avg_total": _avg(totals),
    }


def _workload_dynamics(prepared: dict, granularity: str) -> dict:
    buckets: dict[str, dict] = {}
    for call in prepared["calls"]:
        if call.start_time is None:
            continue
        key = _bucket_key(call.start_time, granularity)
        bucket = buckets.setdefault(key, {"in": 0, "out": 0, "lost": 0, "total": 0})
        bucket["total"] += 1
        if call.direction == "in":
            bucket["in"] += 1
        elif call.direction == "out":
            bucket["out"] += 1
        if _is_lost(call):
            bucket["lost"] += 1
    dates = sorted(buckets)
    return {
        "dates": dates,
        "series": [
            {"key": "in", "data": [buckets[date]["in"] for date in dates]},
            {"key": "out", "data": [buckets[date]["out"] for date in dates]},
            {"key": "lost", "data": [buckets[date]["lost"] for date in dates]},
        ],
        "counts": [buckets[date]["total"] for date in dates],
    }


def build_workload_report(session: Session, user: User, payload: dict) -> dict:
    prepared = _prepare(session, user, payload)
    accs = _accumulate(prepared)
    managers = _finalize_managers(accs, prepared["catalog"])
    analyzed = sum(acc["calls_analyzed"] for acc in accs.values())
    summary = _workload_summary(prepared["calls"], analyzed)
    hours = [0] * 24
    for call in prepared["calls"]:
        if call.start_time is not None:
            hours[call.start_time.hour] += 1
    return {
        "meta": _base_meta(prepared, payload),
        "summary": summary,
        "managers": managers,
        "dynamics": _workload_dynamics(
            prepared, str(payload.get("granularity") or "day")
        ),
        "hours": hours,
    }


def build_lost_report(session: Session, user: User, payload: dict) -> dict:
    prepared = _prepare(session, user, payload)
    accs = _accumulate(prepared)
    managers = _finalize_managers(accs, prepared["catalog"])
    calls = prepared["calls"]
    lost_calls = [call for call in calls if _is_lost(call)]
    total = len(calls)
    incoming = len([call for call in calls if call.direction == "in"])
    lost = len(lost_calls)
    unique_lost = len([call for call in lost_calls if call.is_unique])
    reasons = Counter(call.finish_reason or "unknown" for call in lost_calls)
    reason_rows = [
        {"reason": reason, "count": count, "pct": _pct(count, lost)}
        for reason, count in reasons.most_common()
    ]
    waits = [
        call.wait_time_duration
        for call in lost_calls
        if call.wait_time_duration is not None
    ]
    by_direction = Counter(call.direction for call in lost_calls)

    buckets: dict[str, int] = {}
    for call in lost_calls:
        if call.start_time is not None:
            key = _bucket_key(call.start_time, str(payload.get("granularity") or "day"))
            buckets[key] = buckets.get(key, 0) + 1
    dates = sorted(buckets)

    return {
        "meta": _base_meta(prepared, payload),
        "summary": {
            "calls_total": total,
            "incoming": incoming,
            "lost": lost,
            "lost_pct": _pct(lost, incoming),
            "unique_lost": unique_lost,
            "unique_lost_pct": _pct(unique_lost, lost),
            "avg_wait": _avg(waits),
            "top_reason": reason_rows[0] if reason_rows else None,
            "by_direction": dict(by_direction),
        },
        "managers": managers,
        "reasons": reason_rows,
        "dynamics": {
            "dates": dates,
            "series": [{"key": "lost", "data": [buckets[date] for date in dates]}],
        },
    }


def build_coverage_report(session: Session, user: User, payload: dict) -> dict:
    prepared = _prepare(session, user, payload)
    accs = _accumulate(prepared)
    managers = _finalize_managers(accs, prepared["catalog"])
    calls = prepared["calls"]
    total = len(calls)
    with_speech = len([call for call in calls if call.speech_id])
    analyzed = len([call for call in calls if _is_analyzed(call)])
    with_tags = len([call for call in calls if call.tags])
    no_employee = len([call for call in calls if call.employee_id is None])
    no_tags = len([call for call in calls if _is_analyzed(call) and not call.tags])

    dictionaries = list(prepared["dictionaries"].values())
    scored = [item for item in dictionaries if item["problem_score"] is not None]
    positive = [item for item in scored if item["problem_score"] == 0]
    negative = [item for item in scored if item["problem_score"] > 0]

    dictionary_calls: Counter = Counter()
    dictionary_managers: dict[int, set[int]] = defaultdict(set)
    unscored_calls = 0
    unscored_tags: Counter = Counter()
    for item in prepared["evaluations"]:
        call: Call = item["call"]
        employee: Optional[Employee] = item["employee"]
        for raw in call.tags or []:
            if not isinstance(raw, dict):
                continue
            tag = _tag_meta(raw, prepared["dictionaries"])
            dictionary_calls[tag["id"]] += 1
            if employee is not None:
                dictionary_managers[tag["id"]].add(employee.id)
            if tag["score"] is None:
                unscored_calls += 1
                unscored_tags[tag["name"]] += 1

    dictionary_rows = []
    for item in sorted(dictionaries, key=lambda row: row["name"] or ""):
        dictionary_id = item["id"]
        dictionary_rows.append(
            {
                **item,
                "kind": _tag_kind(item["problem_score"]),
                "severity": _severity_key(item["problem_score"]),
                "calls": dictionary_calls.get(dictionary_id, 0),
                "managers": len(dictionary_managers.get(dictionary_id, set())),
            }
        )
    dictionary_rows.sort(key=lambda row: (-row["calls"], row["name"] or ""))

    return {
        "meta": _base_meta(prepared, payload),
        "summary": {
            "calls_total": total,
            "with_speech": with_speech,
            "speech_pct": _pct(with_speech, total),
            "analyzed": analyzed,
            "coverage_pct": _pct(analyzed, total),
            "with_tags": with_tags,
            "with_tags_pct": _pct(with_tags, total),
            "no_employee": no_employee,
            "no_employee_pct": _pct(no_employee, total),
            "no_tags": no_tags,
            "unscored_calls": unscored_calls,
            "dictionaries_total": len(dictionaries),
            "dictionaries_scored": len(scored),
            "dictionaries_positive": len(positive),
            "dictionaries_negative": len(negative),
            "dictionaries_neutral": len(dictionaries) - len(scored),
        },
        "managers": managers,
        "dictionaries": dictionary_rows,
        "unscored_tags": [
            {"name": name, "calls": count}
            for name, count in unscored_tags.most_common(20)
        ],
    }
