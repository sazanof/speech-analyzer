import logging
import threading
from datetime import datetime

from sqlalchemy import func
from sqlmodel import select

from calls_web.database import session_scope
from calls_web.models import WebhookDelivery
from calls_web.services.outbound_webhooks import (
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_SENDING,
    STATUS_SENT,
    process_due_deliveries,
    reset_stuck_deliveries,
)
from calls_web.settings import settings

try:
    from classes.worker_logging import worker_log
except Exception:  # noqa: BLE001 - изолированный запуск calls_web без speech-analyzer
    def worker_log(channel: str, message: str, level: str = "info") -> None:
        getattr(logging.getLogger(f"worker.{channel}"), level, logging.getLogger(f"worker.{channel}").info)(
            message
        )


class OutboundWebhookWorker:
    """Фоновый воркер очереди исходящих вебхуков."""

    def __init__(self, poll_interval: float | None = None):
        self.poll_interval = poll_interval or settings.OUTBOUND_WEBHOOK_POLL_INTERVAL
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
            reset_stuck_deliveries()
            self._thread = threading.Thread(
                target=self._run,
                name="outbound-webhooks",
                daemon=True,
            )
            self._thread.start()
            worker_log("outbound_webhooks", "Воркер исходящих вебхуков запущен")

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        thread = None
        with self._lock:
            thread = self._thread
            self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=5)
        worker_log("outbound_webhooks", "Воркер исходящих вебхуков остановлен")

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
                worker_log("outbound_webhooks", f"Ошибка обработки очереди: {exc}", "error")
            self._wake.wait(self.poll_interval)
            self._wake.clear()

    def _process_once(self) -> None:
        self._processing = True
        try:
            result = process_due_deliveries()
            if result["claimed"]:
                self._last_activity = datetime.now()
                worker_log(
                    "outbound_webhooks",
                    "Очередь: отправлено={sent}, ошибок={failed}, повтор={retried}".format(**result),
                )
        finally:
            self._processing = False

    def status(self) -> dict:
        try:
            with session_scope() as session:
                rows = session.exec(
                    select(WebhookDelivery.status, func.count(WebhookDelivery.id)).group_by(
                        WebhookDelivery.status
                    )
                ).all()
                counts = {status: count for status, count in rows}
                latest = session.exec(
                    select(WebhookDelivery).order_by(WebhookDelivery.updated_at.desc())
                ).first()
                last_error_row = session.exec(
                    select(WebhookDelivery)
                    .where(WebhookDelivery.last_error.is_not(None))
                    .order_by(WebhookDelivery.updated_at.desc())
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


outbound_webhook_worker = OutboundWebhookWorker()


def wake_outbound_webhook_worker() -> None:
    outbound_webhook_worker.wake()
