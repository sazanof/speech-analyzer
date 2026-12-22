import logging
import threading
from datetime import datetime

from sqlalchemy import func
from sqlmodel import select

from calls_web.database import session_scope
from calls_web.models import Notification
from calls_web.services.notifications import (
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_SENDING,
    STATUS_SENT,
    process_due_notifications,
    reset_stuck_notifications,
)

try:
    from classes.worker_logging import worker_log
except Exception:  # noqa: BLE001 - изолированный запуск calls_web без speech-analyzer
    def worker_log(channel: str, message: str, level: str = "info") -> None:
        getattr(logging.getLogger(f"worker.{channel}"), level, logging.getLogger(f"worker.{channel}").info)(
            message
        )


class NotificationWorker:
    """Фоновый воркер очереди уведомлений."""

    def __init__(self, poll_interval: float = 5.0):
        self.poll_interval = poll_interval
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._lock = threading.Lock()
        self._processing = False
        self._last_error: str | None = None
        self._last_activity: datetime | None = None

    def start(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self._wake.clear()
            reset_stuck_notifications()
            self._thread = threading.Thread(
                target=self._run,
                name="notifications",
                daemon=True,
            )
            self._thread.start()
            worker_log("notifications", "Воркер уведомлений запущен")

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        thread = None
        with self._lock:
            thread = self._thread
            self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=5)
        worker_log("notifications", "Воркер уведомлений остановлен")

    def wake(self) -> None:
        self._wake.set()

    @property
    def is_running(self) -> bool:
        return bool(
            self._thread is not None
            and self._thread.is_alive()
            and not self._stop.is_set()
        )

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self._process_once()
            except Exception as exc:  # noqa: BLE001 - воркер не должен падать
                self._last_error = str(exc)
                worker_log("notifications", f"Ошибка обработки очереди: {exc}", "error")
            self._wake.wait(self.poll_interval)
            self._wake.clear()

    def _process_once(self) -> None:
        self._processing = True
        try:
            result = process_due_notifications()
            if result["claimed"]:
                self._last_activity = datetime.now()
                worker_log(
                    "notifications",
                    "Очередь: отправлено={sent}, ошибок={failed}, повтор={retried}".format(**result),
                )
        finally:
            self._processing = False

    def status(self) -> dict:
        try:
            with session_scope() as session:
                rows = session.exec(
                    select(Notification.status, func.count(Notification.id)).group_by(
                        Notification.status
                    )
                ).all()
                counts = {status: count for status, count in rows}
                latest = session.exec(
                    select(Notification).order_by(Notification.updated_at.desc())
                ).first()
                last_error_row = session.exec(
                    select(Notification)
                    .where(Notification.last_error.is_not(None))
                    .order_by(Notification.updated_at.desc())
                ).first()
                last_activity = latest.updated_at if latest is not None else self._last_activity
                last_error = last_error_row.last_error if last_error_row else self._last_error
        except Exception as exc:  # noqa: BLE001 - сломанный воркер не должен ломать страницу
            return {"available": False, "error": str(exc), "running": False}
        return {
            "available": True,
            "running": self.is_running,
            "queue": counts.get(STATUS_PENDING, 0),
            "active": 1 if self._processing else 0,
            "max_workers": 1,
            "processed": counts.get(STATUS_SENT, 0),
            "failed": counts.get(STATUS_FAILED, 0),
            "pending": counts.get(STATUS_PENDING, 0),
            "sending": counts.get(STATUS_SENDING, 0),
            "sent": counts.get(STATUS_SENT, 0),
            "last_activity": last_activity.isoformat() if last_activity else None,
            "last_error": last_error,
        }


notification_worker = NotificationWorker()


def wake_notification_worker() -> None:
    notification_worker.wake()
