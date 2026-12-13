import logging
import threading
import time
import traceback
from datetime import datetime
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlmodel import Session, select

from calls_web.database import session_scope
from calls_web.models import JobRun, ScheduledJob
from calls_web.services.jobs import JOBS, seed_jobs
from calls_web.services.speech import fetch_health
from calls_web.settings import settings

logger = logging.getLogger(__name__)

_scheduler: Optional[BackgroundScheduler] = None
_scheduler_lock = threading.Lock()
_job_locks: dict[str, threading.Lock] = {}
_job_locks_guard = threading.Lock()


def _job_lock(key: str) -> threading.Lock:
    with _job_locks_guard:
        return _job_locks.setdefault(key, threading.Lock())


def _scheduler_instance() -> BackgroundScheduler:
    global _scheduler
    with _scheduler_lock:
        if _scheduler is None:
            _scheduler = BackgroundScheduler(
                timezone="Europe/Moscow",
                job_defaults={
                    "coalesce": True,
                    "max_instances": 1,
                    "misfire_grace_time": 300,
                },
            )
        return _scheduler


def _trigger(cron: str, timezone: str) -> CronTrigger:
    return CronTrigger.from_crontab(cron, timezone=timezone)


def next_runs(cron: str, timezone: str, count: int = 5) -> list[datetime]:
    trigger = _trigger(cron, timezone)
    now = datetime.now(trigger.timezone)
    result = []
    previous = None
    for _ in range(count):
        nxt = trigger.get_next_fire_time(previous, now if previous is None else previous)
        if nxt is None:
            break
        result.append(nxt)
        previous = nxt
    return result


def _mark_interrupted(session: Session) -> None:
    for run in session.exec(select(JobRun).where(JobRun.status == "running")).all():
        run.status = "interrupted"
        run.finished_at = datetime.now()
        session.add(run)
    session.commit()


def _register(scheduler: BackgroundScheduler, job: ScheduledJob) -> None:
    scheduler.add_job(
        _scheduled_entry,
        trigger=_trigger(job.cron, job.timezone),
        id=job.key,
        args=[job.key],
        replace_existing=True,
        max_instances=1,
        coalesce=True,
        misfire_grace_time=300,
    )


def start_scheduler() -> BackgroundScheduler:
    scheduler = _scheduler_instance()
    if scheduler.running:
        return scheduler

    with session_scope() as session:
        seed_jobs(session)
        _mark_interrupted(session)

    with session_scope() as session:
        for job in session.exec(select(ScheduledJob).where(ScheduledJob.enabled.is_(True))).all():
            try:
                _register(scheduler, job)
            except Exception:
                logger.exception("Cannot register scheduled job %s", job.key)

    scheduler.start()
    logger.info("Scheduler started with %s jobs", len(scheduler.get_jobs()))
    return scheduler


def shutdown_scheduler() -> None:
    global _scheduler
    with _scheduler_lock:
        if _scheduler is not None and _scheduler.running:
            _scheduler.shutdown(wait=False)
            logger.info("Scheduler stopped")
        _scheduler = None


def _start_run(key: str, trigger: str, user_id: Optional[int]) -> Optional[int]:
    lock = _job_lock(key)
    if not lock.acquire(blocking=False):
        return None
    try:
        with session_scope() as session:
            job = session.exec(select(ScheduledJob).where(ScheduledJob.key == key)).first()
            if job is None:
                lock.release()
                return None
            if trigger == "schedule" and not job.enabled:
                lock.release()
                return None
            run = JobRun(
                job_key=key,
                trigger=trigger,
                status="running",
                started_at=datetime.now(),
                triggered_by_user_id=user_id,
            )
            session.add(run)
            session.commit()
            session.refresh(run)
            return run.id
    except Exception:
        lock.release()
        raise


def _execute_run(run_id: int, key: str) -> None:
    started = time.monotonic()
    error = None
    output = None
    status = "success"
    try:
        definition = JOBS[key]
        output = definition.handler()
    except Exception as exc:
        status = "failed"
        error = "".join(traceback.format_exception_only(type(exc), exc)).strip()
        logger.exception("Scheduled job %s failed", key)
    finally:
        duration = int((time.monotonic() - started) * 1000)
        with session_scope() as session:
            run = session.get(JobRun, run_id)
            if run is not None:
                run.status = status
                run.finished_at = datetime.now()
                run.duration_ms = duration
                run.error = error[:8000] if error else None
                if output is not None:
                    import json

                    try:
                        run.output = json.dumps(output, ensure_ascii=False, default=str)[:8000]
                    except TypeError:
                        run.output = str(output)[:8000]
                session.add(run)
        _job_lock(key).release()


def _scheduled_entry(key: str) -> None:
    run_id = _start_run(key, "schedule", None)
    if run_id is None:
        logger.warning("Scheduled job %s is already running; skip", key)
        return
    _execute_run(run_id, key)


def run_job(key: str, user_id: Optional[int] = None) -> Optional[int]:
    definition = JOBS.get(key)
    if definition is None:
        raise KeyError(key)
    if not definition.allow_manual_run:
        raise PermissionError(key)
    with session_scope() as session:
        seed_jobs(session)
    run_id = _start_run(key, "manual", user_id)
    if run_id is None:
        return None
    threading.Thread(
        target=_execute_run,
        args=(run_id, key),
        name=f"job-{key}",
        daemon=True,
    ).start()
    return run_id


def _db_job(session: Session, key: str) -> ScheduledJob:
    job = session.exec(select(ScheduledJob).where(ScheduledJob.key == key)).first()
    if job is None:
        raise KeyError(key)
    return job


def pause_job(key: str) -> ScheduledJob:
    with session_scope() as session:
        seed_jobs(session)
        job = _db_job(session, key)
        job.enabled = False
        session.add(job)
    scheduler = _scheduler_instance()
    if scheduler.running:
        try:
            scheduler.pause_job(key)
        except Exception:
            pass
    with session_scope() as session:
        return _db_job(session, key)


def resume_job(key: str) -> ScheduledJob:
    with session_scope() as session:
        seed_jobs(session)
        job = _db_job(session, key)
        job.enabled = True
        session.add(job)
    scheduler = _scheduler_instance()
    if scheduler.running:
        try:
            scheduler.resume_job(key)
        except Exception:
            with session_scope() as session:
                _register(scheduler, _db_job(session, key))
    with session_scope() as session:
        return _db_job(session, key)


def update_job(
    key: str,
    *,
    cron: Optional[str] = None,
    enabled: Optional[bool] = None,
    timezone: Optional[str] = None,
) -> ScheduledJob:
    with session_scope() as session:
        seed_jobs(session)
        job = _db_job(session, key)
        if cron is not None:
            _trigger(cron, timezone or job.timezone)
            job.cron = cron
        if timezone is not None:
            _trigger(job.cron, timezone)
            job.timezone = timezone
        if enabled is not None:
            job.enabled = enabled
        session.add(job)
        session.commit()
        session.refresh(job)
        enabled_value = bool(job.enabled)

    scheduler = _scheduler_instance()
    if scheduler.running:
        try:
            scheduler.remove_job(key)
        except Exception:
            pass
        if enabled_value:
            with session_scope() as session:
                _register(scheduler, _db_job(session, key))
    return key


def list_jobs() -> list[dict]:
    with session_scope() as session:
        seed_jobs(session)
        jobs = session.exec(select(ScheduledJob).order_by(ScheduledJob.title)).all()
        return [_job_state(session, job) for job in jobs]


def get_job(key: str) -> dict:
    with session_scope() as session:
        seed_jobs(session)
        return _job_state(session, _db_job(session, key))


def _job_state(session: Session, job: ScheduledJob) -> dict:
    last_run = session.exec(
        select(JobRun).where(JobRun.job_key == job.key).order_by(JobRun.started_at.desc())
    ).first()
    running = session.exec(
        select(JobRun).where(JobRun.job_key == job.key, JobRun.status == "running")
    ).first()
    scheduler = _scheduler_instance()
    next_run = None
    if scheduler.running:
        try:
            scheduled = scheduler.get_job(job.key)
            next_run = scheduled.next_run_time if scheduled else None
        except Exception:
            next_run = None
    if next_run is None and job.enabled:
        try:
            upcoming = next_runs(job.cron, job.timezone, 1)
            next_run = upcoming[0] if upcoming else None
        except Exception:
            next_run = None

    return {
        "key": job.key,
        "title": job.title,
        "description": job.description,
        "cron": job.cron,
        "timezone": job.timezone,
        "enabled": bool(job.enabled),
        "running": running is not None,
        "next_run_at": next_run.isoformat() if next_run else None,
        "next_runs": [item.isoformat() for item in next_runs(job.cron, job.timezone)]
        if job.enabled
        else [],
        "last_run": {
            "id": last_run.id,
            "status": last_run.status,
            "trigger": last_run.trigger,
            "started_at": last_run.started_at.isoformat() if last_run.started_at else None,
            "finished_at": last_run.finished_at.isoformat() if last_run.finished_at else None,
            "duration_ms": last_run.duration_ms,
            "error": last_run.error,
        }
        if last_run
        else None,
    }


def list_runs(key: str, limit: int = 50) -> list[dict]:
    with session_scope() as session:
        runs = session.exec(
            select(JobRun)
            .where(JobRun.job_key == key)
            .order_by(JobRun.started_at.desc())
            .limit(limit)
        ).all()
        return [
            {
                "id": run.id,
                "trigger": run.trigger,
                "status": run.status,
                "started_at": run.started_at.isoformat() if run.started_at else None,
                "finished_at": run.finished_at.isoformat() if run.finished_at else None,
                "duration_ms": run.duration_ms,
                "output": run.output,
                "error": run.error,
                "triggered_by_user_id": run.triggered_by_user_id,
            }
            for run in runs
        ]


def pause_all() -> None:
    for job in list_jobs():
        pause_job(job["key"])


def resume_all() -> None:
    for job in list_jobs():
        resume_job(job["key"])


def scheduler_health() -> dict:
    scheduler = _scheduler_instance()
    jobs = scheduler.get_jobs() if scheduler.running else []
    speech = fetch_health()
    with session_scope() as session:
        session.execute(select(1))
        last_sync = session.exec(
            select(JobRun)
            .where(JobRun.job_key == "novofon.sync")
            .order_by(JobRun.started_at.desc())
        ).first()
        last_sync_at = last_sync.started_at.isoformat() if last_sync and last_sync.started_at else None
        last_sync_status = last_sync.status if last_sync else None
    return {
        "scheduler": {
            "running": bool(scheduler.running),
            "jobs": len(jobs),
            "next_run_at": min(
                (job.next_run_time.isoformat() for job in jobs if job.next_run_time),
                default=None,
            ),
        },
        "database": {"ok": True},
        "speech_analyzer": speech,
        "novofon": {
            "configured": bool(settings.NOVOFON_API_KEY),
            "last_sync": last_sync_at,
            "last_status": last_sync_status,
        },
    }


def run_scheduler() -> None:
    start_scheduler()
    try:
        while True:
            time.sleep(60)
    except KeyboardInterrupt:
        pass
    finally:
        shutdown_scheduler()


def start_scheduler_thread() -> threading.Thread:
    """Compatibility helper for callers that only need a non-blocking start."""
    start_scheduler()
    return threading.current_thread()
