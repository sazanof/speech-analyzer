from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from calls_web.auth import require_admin
from calls_web.models import User
from calls_web.scheduler import (
    get_job,
    list_jobs,
    list_runs,
    pause_all,
    pause_job,
    resume_all,
    resume_job,
    run_job,
    scheduler_health,
    update_job,
)

router = APIRouter(prefix="/admin/scheduler", tags=["scheduler"])


class JobUpdate(BaseModel):
    cron: str | None = None
    enabled: bool | None = None
    timezone: str | None = None


@router.get("/jobs")
def jobs(_user: User = Depends(require_admin)):
    return list_jobs()


@router.get("/jobs/{key}")
def job(key: str, _user: User = Depends(require_admin)):
    try:
        return get_job(key)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Job not found") from exc


@router.put("/jobs/{key}")
def edit_job(key: str, payload: JobUpdate, _user: User = Depends(require_admin)):
    try:
        update_job(
            key,
            cron=payload.cron,
            enabled=payload.enabled,
            timezone=payload.timezone,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Job not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid cron or timezone: {exc}") from exc
    return get_job(key)


@router.post("/jobs/{key}/run")
def run(key: str, user: User = Depends(require_admin)):
    try:
        run_id = run_job(key, user_id=user.id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Job not found") from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail="Manual run is disabled for this job") from exc
    if run_id is None:
        raise HTTPException(status_code=409, detail="Job is already running")
    return {"success": True, "run_id": run_id}


@router.post("/jobs/{key}/pause")
def pause(key: str, _user: User = Depends(require_admin)):
    try:
        pause_job(key)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Job not found") from exc
    return get_job(key)


@router.post("/jobs/{key}/resume")
def resume(key: str, _user: User = Depends(require_admin)):
    try:
        resume_job(key)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Job not found") from exc
    return get_job(key)


@router.get("/jobs/{key}/runs")
def runs(key: str, limit: int = 50, _user: User = Depends(require_admin)):
    return list_runs(key, limit=max(1, min(limit, 200)))


@router.get("/health")
def health(_user: User = Depends(require_admin)):
    return scheduler_health()


@router.post("/pause-all")
def pause_all_jobs(_user: User = Depends(require_admin)):
    pause_all()
    return {"success": True}


@router.post("/resume-all")
def resume_all_jobs(_user: User = Depends(require_admin)):
    resume_all()
    return {"success": True}
