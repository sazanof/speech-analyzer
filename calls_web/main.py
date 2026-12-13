import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from calls_web.app import install
from calls_web.database import create_db_and_tables
from calls_web.scheduler import shutdown_scheduler, start_scheduler_thread
from calls_web.settings import settings

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.AUTO_CREATE_TABLES:
        create_db_and_tables()
    if settings.ENABLE_SCHEDULER:
        start_scheduler_thread()
    yield
    shutdown_scheduler()


def create_app() -> FastAPI:
    app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)

    @app.get("/health")
    def health():
        return {"status": "healthy", "service": "calls-web"}

    install(app)
    return app


app = create_app()
