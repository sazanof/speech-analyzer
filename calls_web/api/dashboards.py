from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlmodel import Session, select

from calls_web.api.searches import serialize_search
from calls_web.auth import require_moderator
from calls_web.database import get_session
from calls_web.models import DashboardPanel, Search, User, UserDashboard

router = APIRouter(prefix="/admin", tags=["dashboards"])


def serialize_panel(session: Session, panel: DashboardPanel) -> dict:
    search = session.get(Search, panel.search_id) if panel.search_id else None
    return {
        "id": panel.id,
        "user_id": panel.user_id,
        "dashboard_id": panel.dashboard_id,
        "search_id": panel.search_id,
        "name": panel.name,
        "order": panel.order,
        "options": panel.options or {"cols": 12, "responsive": True},
        "filter": panel.filter or {},
        "search": serialize_search(session, search) if search else None,
    }


def serialize_dashboard(session: Session, dashboard: UserDashboard) -> dict:
    panels = session.exec(
        select(DashboardPanel)
        .where(DashboardPanel.dashboard_id == dashboard.id)
        .order_by(DashboardPanel.order)
    ).all()
    return {
        "id": dashboard.id,
        "user_id": dashboard.user_id,
        "name": dashboard.name,
        "default": bool(dashboard.default),
        "order": dashboard.order,
        "panels": [serialize_panel(session, panel) for panel in panels],
    }


def _dashboard_or_404(session: Session, user: User, dashboard_id: int) -> UserDashboard:
    dashboard = session.get(UserDashboard, dashboard_id)
    if dashboard is None or dashboard.user_id != user.id:
        raise HTTPException(status_code=404, detail="Dashboard not found")
    return dashboard


@router.get("/dashboards")
def list_dashboards(
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    dashboards = session.exec(
        select(UserDashboard).where(UserDashboard.user_id == user.id).order_by(UserDashboard.order)
    ).all()
    return [serialize_dashboard(session, dashboard) for dashboard in dashboards]


@router.post("/dashboards")
def create_dashboard(
    payload: dict,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    is_default = bool(payload.get("default"))
    if is_default:
        for dashboard in session.exec(
            select(UserDashboard).where(UserDashboard.user_id == user.id)
        ).all():
            dashboard.default = False
            session.add(dashboard)

    order = payload.get("order")
    if order is None:
        order = session.exec(
            select(func.count(UserDashboard.id)).where(UserDashboard.user_id == user.id)
        ).one()

    dashboard = UserDashboard(
        user_id=user.id,
        name=payload.get("name"),
        default=is_default,
        order=int(order or 0),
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
    if bool(payload.get("default")):
        for item in session.exec(
            select(UserDashboard).where(UserDashboard.user_id == user.id)
        ).all():
            item.default = False
            session.add(item)
    dashboard.name = payload.get("name", dashboard.name)
    dashboard.default = bool(payload.get("default", dashboard.default))
    dashboard.order = int(payload.get("order", dashboard.order) or 0)
    session.add(dashboard)
    session.commit()
    session.refresh(dashboard)
    return serialize_dashboard(session, dashboard)


@router.delete("/dashboards/{dashboard_id}")
def delete_dashboard(
    dashboard_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    dashboard = _dashboard_or_404(session, user, dashboard_id)
    for panel in session.exec(
        select(DashboardPanel).where(DashboardPanel.dashboard_id == dashboard.id)
    ).all():
        session.delete(panel)
    session.delete(dashboard)
    session.commit()
    return {"success": True}


@router.post("/panels")
def create_panel(
    payload: dict,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    dashboard = _dashboard_or_404(session, user, int(payload.get("dashboard") or 0))
    filter_data = payload.get("filter") or {}
    search_id = filter_data.get("active_search_id")
    if not search_id:
        raise HTTPException(status_code=422, detail="No search id passed")
    panel = DashboardPanel(
        user_id=user.id,
        dashboard_id=dashboard.id,
        search_id=int(search_id),
        name=payload.get("name"),
        order=int(payload.get("order") or 0),
        options=payload.get("options") or {"cols": 12, "responsive": True},
        filter=filter_data,
    )
    session.add(panel)
    session.commit()
    session.refresh(panel)
    return serialize_panel(session, panel)


@router.put("/panels/{panel_id}")
def update_panel(
    panel_id: int,
    payload: dict,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    panel = session.get(DashboardPanel, panel_id)
    if panel is None:
        raise HTTPException(status_code=404, detail="Panel not found")
    _dashboard_or_404(session, user, panel.dashboard_id)
    panel.name = payload.get("name", panel.name)
    panel.order = int(payload.get("order", panel.order) or 0)
    panel.options = payload.get("options", panel.options)
    session.add(panel)
    session.commit()
    session.refresh(panel)
    return serialize_panel(session, panel)


@router.delete("/panels/{panel_id}")
def delete_panel(
    panel_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    panel = session.get(DashboardPanel, panel_id)
    if panel is None:
        raise HTTPException(status_code=404, detail="Panel not found")
    _dashboard_or_404(session, user, panel.dashboard_id)
    session.delete(panel)
    session.commit()
    return {"success": True}
