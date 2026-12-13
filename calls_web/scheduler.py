import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable, Optional

from sqlmodel import select

from calls_web.database import session_scope
from calls_web.models import Call
from calls_web.services.bitrix import BitrixClient, BitrixError
from calls_web.services.novofon_api import sync_all
from calls_web.services.reports import send_operator_workload, send_search_reports
from calls_web.services.speech import enqueue_recording, sync_call_speech_data
from calls_web.services.unique_lost import check_unique_lost

logger = logging.getLogger(__name__)


def _sync_virtual_numbers():
    with session_scope() as session:
        sync_all(session)


def _check_unique_lost():
    with session_scope() as session:
        check_unique_lost(session)


def _sync_speech_tags():
    with session_scope() as session:
        for call in session.exec(
            select(Call).where(Call.speech_id.is_not(None), Call.analyze_finished.is_(False))
        ).all():
            sync_call_speech_data(session, call)


def _enqueue_pending_speech():
    with session_scope() as session:
        for call in session.exec(
            select(Call).where(
                Call.speech_id.is_(None),
                Call.call_record_file.is_not(None),
                Call.analyze_finished.is_(False),
            )
        ).all():
            enqueue_recording(session, call)


def _sync_bitrix_users():
    with session_scope() as session:
        try:
            BitrixClient().sync_users(session)
        except BitrixError as exc:
            logger.warning("Bitrix sync failed: %s", exc)


@dataclass
class ScheduledTask:
    name: str
    handler: Callable[[], None]
    interval: Optional[timedelta] = None
    at_times: list[str] = field(default_factory=list)
    last_run: Optional[datetime] = None
    last_day: Optional[str] = None


TASKS = [
    ScheduledTask("sync-virtual-numbers", _sync_virtual_numbers, interval=timedelta(hours=4)),
    ScheduledTask("check-unique-lost", _check_unique_lost, interval=timedelta(minutes=30)),
    ScheduledTask("sync-speech-tags", _sync_speech_tags, interval=timedelta(hours=1)),
    ScheduledTask("enqueue-pending-speech", _enqueue_pending_speech, interval=timedelta(minutes=10)),
    ScheduledTask("notify-searches", lambda: _run_reports(send_search_reports), at_times=["09:00"]),
    ScheduledTask(
        "operator-workload",
        lambda: _run_reports(send_operator_workload),
        at_times=["10:00", "14:00", "18:00", "23:50"],
    ),
    ScheduledTask("sync-bitrix-users", _sync_bitrix_users, at_times=["03:00"]),
]


def _run_reports(handler):
    with session_scope() as session:
        handler(session)


def _due(task: ScheduledTask, now: datetime) -> bool:
    if task.interval is not None:
        if task.last_run is None or now - task.last_run >= task.interval:
            return True
    if task.at_times and now.strftime("%H:%M") in task.at_times:
        return task.last_day != now.strftime("%Y-%m-%d")
    return False


def run_scheduler() -> None:
    logger.info("Scheduler started")
    while True:
        now = datetime.now()
        for task in TASKS:
            if not _due(task, now):
                continue
            try:
                logger.info("Running scheduled task %s", task.name)
                task.handler()
            except Exception:
                logger.exception("Scheduled task %s failed", task.name)
            finally:
                task.last_run = now
                if task.at_times:
                    task.last_day = now.strftime("%Y-%m-%d")
        time.sleep(30)


def start_scheduler_thread() -> threading.Thread:
    thread = threading.Thread(target=run_scheduler, name="calls-scheduler", daemon=True)
    thread.start()
    return thread
