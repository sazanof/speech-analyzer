from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from calls_web.auth import require_moderator
from calls_web.database import get_session
from calls_web.models import User
from calls_web.services.reporting import (
    build_coverage_report,
    build_lost_report,
    build_quality_report,
    build_standards_report,
    build_workload_report,
)

router = APIRouter(prefix="/admin/reports", tags=["reports"])

BUILDERS = {
    "quality": build_quality_report,
    "standards": build_standards_report,
    "workload": build_workload_report,
    "lost": build_lost_report,
    "coverage": build_coverage_report,
}


def _build(kind: str, payload: dict, session: Session, user: User) -> dict:
    try:
        return BUILDERS[kind](session, user, payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/quality")
def quality_report(
    payload: dict,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    """Качество звонков по сотрудникам из выбранной поисковой модели."""
    return _build("quality", payload, session, user)


@router.post("/standards")
def standards_report(
    payload: dict,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    """Соблюдение стандартов разговора: приветствие, компания, прощание и т.д."""
    return _build("standards", payload, session, user)


@router.post("/workload")
def workload_report(
    payload: dict,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    """Нагрузка и SLA: входящие, исходящие, потери, средние длительности."""
    return _build("workload", payload, session, user)


@router.post("/lost")
def lost_report(
    payload: dict,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    """Потерянные звонки: причины, уникальные потери, ожидание."""
    return _build("lost", payload, session, user)


@router.post("/coverage")
def coverage_report(
    payload: dict,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    """Покрытие анализа и качество данных: речь, теги, словари, сотрудники."""
    return _build("coverage", payload, session, user)
