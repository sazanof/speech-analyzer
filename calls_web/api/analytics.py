"""API аналитических дашбордов и виджетов."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlmodel import Session, select

from calls_web.auth import require_moderator
from calls_web.database import get_session
from calls_web.models import AnalyticsDashboard, AnalyticsWidget, Search, User
from calls_web.services.analytics import (
    build_widget_data,
    resolve_period,
    validate_widget_type,
    widget_catalog,
)
from calls_web.services.calls import get_search

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/analytics", tags=["analytics"])

MIN_COLS = 1
MAX_COLS = 12
MIN_ROWS = 5
MAX_ROWS = 30
DEFAULT_COLS = 6
DEFAULT_ROWS = 9


def _search_name(session: Session, search_id: int) -> str | None:
    search = session.get(Search, search_id)
    return search.name if search else None


def serialize_widget(session: Session, widget: AnalyticsWidget) -> dict:
    return {
        "id": widget.id,
        "dashboard_id": widget.dashboard_id,
        "user_id": widget.user_id,
        "search_id": widget.search_id,
        "search_name": _search_name(session, widget.search_id),
        "widget_type": widget.widget_type,
        "title": widget.title,
        "period_preset": widget.period_preset,
        "period_days": widget.period_days,
        "bucket": widget.bucket,
        "options": widget.options or {},
        "order": widget.order,
        "cols": widget.cols,
        "rows": widget.rows,
    }


def serialize_dashboard(session: Session, dashboard: AnalyticsDashboard) -> dict:
    widgets = session.exec(
        select(AnalyticsWidget)
        .where(AnalyticsWidget.dashboard_id == dashboard.id)
        .order_by(AnalyticsWidget.order, AnalyticsWidget.id)
    ).all()
    return {
        "id": dashboard.id,
        "user_id": dashboard.user_id,
        "name": dashboard.name,
        "order": dashboard.order,
        "is_default": bool(dashboard.is_default),
        "widgets": [serialize_widget(session, widget) for widget in widgets],
    }


def _dashboard_or_404(session: Session, user: User, dashboard_id: Any) -> AnalyticsDashboard:
    try:
        identifier = int(dashboard_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=404, detail="Dashboard not found")
    dashboard = session.get(AnalyticsDashboard, identifier)
    if dashboard is None or dashboard.user_id != user.id:
        raise HTTPException(status_code=404, detail="Dashboard not found")
    return dashboard


def _widget_or_404(session: Session, user: User, widget_id: Any) -> AnalyticsWidget:
    try:
        identifier = int(widget_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=404, detail="Widget not found")
    widget = session.get(AnalyticsWidget, identifier)
    if widget is None or widget.user_id != user.id:
        raise HTTPException(status_code=404, detail="Widget not found")
    _dashboard_or_404(session, user, widget.dashboard_id)
    return widget


def _clean_title(value: Any) -> str | None:
    if value is None:
        return None
    text_value = str(value).strip()
    return text_value or None


def _validate_period(payload: dict) -> tuple[str, int, str]:
    preset = str(payload.get("period_preset") or "day")
    period = resolve_period(preset, payload.get("period_days"))
    return period.preset, period.days, period.bucket_unit


def _validate_cols(value: Any) -> int:
    try:
        cols = int(value or DEFAULT_COLS)
    except (TypeError, ValueError):
        cols = DEFAULT_COLS
    if cols < MIN_COLS or cols > MAX_COLS:
        raise ValueError("Некорректная ширина виджета")
    return cols


def _validate_rows(value: Any) -> int:
    try:
        rows = int(value or DEFAULT_ROWS)
    except (TypeError, ValueError):
        rows = DEFAULT_ROWS
    if rows < MIN_ROWS or rows > MAX_ROWS:
        raise ValueError("Некорректная высота виджета")
    return rows


def _validate_search(session: Session, user: User, value: Any) -> Search:
    if value in (None, ""):
        raise ValueError("Не выбрана поисковая модель")
    try:
        return get_search(session, user, value)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _widget_config_from_payload(payload: dict, *, partial: bool = False) -> dict:
    """Проверяет поля виджета и возвращает нормализованные значения."""
    config: dict[str, Any] = {}
    if not partial or "widget_type" in payload:
        config["widget_type"] = validate_widget_type(payload.get("widget_type"))
    if not partial or "period_preset" in payload or "period_days" in payload:
        preset, days, bucket = _validate_period(payload)
        config["period_preset"] = preset
        config["period_days"] = days
        config["bucket"] = bucket
    if not partial or "cols" in payload:
        config["cols"] = _validate_cols(payload.get("cols"))
    if not partial or "rows" in payload:
        config["rows"] = _validate_rows(payload.get("rows"))
    if not partial or "title" in payload:
        config["title"] = _clean_title(payload.get("title"))
    if not partial or "options" in payload:
        options = payload.get("options")
        config["options"] = options if isinstance(options, dict) else {}
    if not partial or "order" in payload:
        config["order"] = int(payload.get("order") or 0)
    return config


@router.get("/catalog")
def get_catalog(_user: User = Depends(require_moderator)):
    return {
        "groups": widget_catalog(),
        "periods": [
            {"value": "hour", "title_key": "Last hour", "bucket": "5min"},
            {"value": "day", "title_key": "Last 24 hours", "bucket": "hour"},
            {"value": "week", "title_key": "Last 7 days", "bucket": "day"},
            {"value": "days", "title_key": "Last X days", "bucket": "day"},
        ],
        "auto_refresh": [0, 30, 60, 300, 900],
    }


@router.get("/dashboards")
def list_dashboards(
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    dashboards = session.exec(
        select(AnalyticsDashboard)
        .where(AnalyticsDashboard.user_id == user.id)
        .order_by(AnalyticsDashboard.order, AnalyticsDashboard.id)
    ).all()
    return [serialize_dashboard(session, dashboard) for dashboard in dashboards]


@router.post("/dashboards")
def create_dashboard(
    payload: dict,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    name = _clean_title(payload.get("name"))
    if not name:
        raise HTTPException(status_code=422, detail="Укажите название дашборда")
    is_default = bool(payload.get("is_default"))
    if is_default:
        for item in session.exec(
            select(AnalyticsDashboard).where(AnalyticsDashboard.user_id == user.id)
        ).all():
            item.is_default = False
            session.add(item)
    order = payload.get("order")
    if order is None:
        order = session.exec(
            select(func.count(AnalyticsDashboard.id)).where(
                AnalyticsDashboard.user_id == user.id
            )
        ).one()
    dashboard = AnalyticsDashboard(
        user_id=user.id,
        name=name,
        order=int(order or 0),
        is_default=is_default,
    )
    session.add(dashboard)
    session.commit()
    session.refresh(dashboard)
    return serialize_dashboard(session, dashboard)


@router.put("/dashboards/{dashboard_id}")
def update_dashboard(
    dashboard_id: int,
    payload: dict,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    dashboard = _dashboard_or_404(session, user, dashboard_id)
    if "name" in payload:
        name = _clean_title(payload.get("name"))
        if not name:
            raise HTTPException(status_code=422, detail="Укажите название дашборда")
        dashboard.name = name
    if bool(payload.get("is_default")):
        for item in session.exec(
            select(AnalyticsDashboard).where(AnalyticsDashboard.user_id == user.id)
        ).all():
            if item.id != dashboard.id and item.is_default:
                item.is_default = False
                session.add(item)
        dashboard.is_default = True
    elif "is_default" in payload:
        dashboard.is_default = False
    if "order" in payload:
        dashboard.order = int(payload.get("order") or 0)
    session.add(dashboard)
    session.commit()
    session.refresh(dashboard)
    return serialize_dashboard(session, dashboard)


@router.put("/dashboards/{dashboard_id}/layout")
def update_layout(
    dashboard_id: int,
    payload: dict,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    """Сохраняет порядок и размеры виджетов после drag-and-drop и resize."""
    dashboard = _dashboard_or_404(session, user, dashboard_id)
    items = payload.get("widgets")
    if not isinstance(items, list):
        raise HTTPException(status_code=422, detail="widgets должен быть списком")
    widgets = {
        widget.id: widget
        for widget in session.exec(
            select(AnalyticsWidget).where(AnalyticsWidget.dashboard_id == dashboard.id)
        ).all()
    }
    try:
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                raise ValueError("Некорректное описание виджета")
            widget_id = int(item.get("id"))
            widget = widgets.get(widget_id)
            if widget is None:
                raise ValueError("Виджет не найден на дашборде")
            widget.order = int(item.get("order", index))
            if "cols" in item:
                widget.cols = _validate_cols(item.get("cols"))
            if "rows" in item:
                widget.rows = _validate_rows(item.get("rows"))
            session.add(widget)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    return serialize_dashboard(session, dashboard)


@router.delete("/dashboards/{dashboard_id}")
def delete_dashboard(
    dashboard_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    dashboard = _dashboard_or_404(session, user, dashboard_id)
    for widget in session.exec(
        select(AnalyticsWidget).where(AnalyticsWidget.dashboard_id == dashboard.id)
    ).all():
        session.delete(widget)
    session.delete(dashboard)
    session.commit()
    return {"success": True}


@router.post("/widgets")
def create_widget(
    payload: dict,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    dashboard = _dashboard_or_404(session, user, payload.get("dashboard_id"))
    search = _validate_search(session, user, payload.get("search_id"))
    try:
        config = _widget_config_from_payload(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if "order" not in payload or payload.get("order") is None:
        config["order"] = session.exec(
            select(func.count(AnalyticsWidget.id)).where(
                AnalyticsWidget.dashboard_id == dashboard.id
            )
        ).one()
    widget = AnalyticsWidget(
        dashboard_id=dashboard.id,
        user_id=user.id,
        search_id=search.id,
        widget_type=config["widget_type"],
        title=config.get("title"),
        period_preset=config["period_preset"],
        period_days=config["period_days"],
        bucket=config["bucket"],
        options=config.get("options") or {},
        order=config["order"],
        cols=config["cols"],
        rows=config["rows"],
    )
    session.add(widget)
    session.commit()
    session.refresh(widget)
    return serialize_widget(session, widget)


@router.put("/widgets/{widget_id}")
def update_widget(
    widget_id: int,
    payload: dict,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    widget = _widget_or_404(session, user, widget_id)
    if "search_id" in payload:
        search = _validate_search(session, user, payload.get("search_id"))
        widget.search_id = search.id
    try:
        config = _widget_config_from_payload(payload, partial=True)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    for key, value in config.items():
        setattr(widget, key, value)
    session.add(widget)
    session.commit()
    session.refresh(widget)
    return serialize_widget(session, widget)


@router.delete("/widgets/{widget_id}")
def delete_widget(
    widget_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    widget = _widget_or_404(session, user, widget_id)
    session.delete(widget)
    session.commit()
    return {"success": True}


def _render_widget(session: Session, user: User, widget: AnalyticsWidget) -> dict:
    result = serialize_widget(session, widget)
    try:
        data = build_widget_data(
            session,
            user,
            {
                "search_id": widget.search_id,
                "widget_type": widget.widget_type,
                "period_preset": widget.period_preset,
                "period_days": widget.period_days,
            },
        )
        result.update(data)
        result["error"] = None
    except (LookupError, ValueError) as exc:
        result.update({"chart": None, "data": None, "meta": None, "error": str(exc)})
    except Exception as exc:  # noqa: BLE001 - один сломанный виджет не ломает дашборд
        logger.exception("Ошибка построения виджета %s", widget.id)
        session.rollback()
        result.update(
            {
                "chart": None,
                "data": None,
                "meta": None,
                "error": "Не удалось построить график",
            }
        )
    return result


@router.post("/render")
def render_dashboard(
    payload: dict,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    dashboard = _dashboard_or_404(session, user, payload.get("dashboard_id"))
    widgets = session.exec(
        select(AnalyticsWidget)
        .where(AnalyticsWidget.dashboard_id == dashboard.id)
        .order_by(AnalyticsWidget.order, AnalyticsWidget.id)
    ).all()
    return {
        "dashboard_id": dashboard.id,
        "generated_at": datetime.now().strftime("%d.%m.%Y %H:%M:%S"),
        "widgets": [_render_widget(session, user, widget) for widget in widgets],
    }


@router.post("/preview")
def preview_widget(
    payload: dict,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    _validate_search(session, user, payload.get("search_id"))
    try:
        config = _widget_config_from_payload(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        data = build_widget_data(
            session,
            user,
            {
                "search_id": payload.get("search_id"),
                "widget_type": config["widget_type"],
                "period_preset": config["period_preset"],
                "period_days": config["period_days"],
            },
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "widget_type": config["widget_type"],
        "title": config.get("title"),
        **data,
        "error": None,
    }
