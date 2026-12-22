from classes.console import configure_utf8_stdio

configure_utf8_stdio()

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from calls_web.app import install
from calls_web.database import create_db_and_tables
from calls_web.migrations_runner import run_migrations
from calls_web.scheduler import shutdown_scheduler, start_scheduler_thread
from calls_web.services.notification_worker import notification_worker
from calls_web.services.outbound_webhook_worker import outbound_webhook_worker
from calls_web.services.workers import register_worker, unregister_worker
from calls_web.settings import settings
from classes.worker_logging import worker_log_path

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    run_migrations()
    if settings.AUTO_CREATE_TABLES and not settings.is_production:
        create_db_and_tables()
    notification_worker.start()
    register_worker(
        "notifications",
        "Notifications",
        "Email notifications queue worker",
        str(worker_log_path("notifications")),
        notification_worker.status,
    )
    outbound_webhook_worker.start()
    register_worker(
        "outbound_webhooks",
        "Outbound webhooks",
        "Outbound webhook delivery worker",
        str(worker_log_path("outbound_webhooks")),
        outbound_webhook_worker.status,
    )
    if settings.ENABLE_SCHEDULER:
        start_scheduler_thread()
    yield
    shutdown_scheduler()
    notification_worker.stop()
    unregister_worker("notifications")
    outbound_webhook_worker.stop()
    unregister_worker("outbound_webhooks")


def create_app() -> FastAPI:
    app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)

    @app.get("/health")
    def health():
        return {"status": "healthy", "service": "calls-web"}

    install(app)
    return app


app = create_app()
