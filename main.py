from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from classes.logger import Logger
from database.migrations import MigrationManager
from database.task_cleanup import TaskCleanup
from middleware.ip_whitelist import IPWhitelistMiddleware
from routes.conversation import conversations
from routes.dictionaries import dictionaries
from routes.recordings import recordings
from routes.tags import tags

from calls_web.app import install as install_calls_web
from calls_web.database import create_db_and_tables as create_calls_tables
from calls_web.scheduler import shutdown_scheduler, start_scheduler_thread
from calls_web.services.workers import register_worker, unregister_worker
from calls_web.settings import settings as calls_settings
from classes.worker_logging import worker_log_path
from classes.settings import settings
from threads.analyze_text_thread import TaskProcessor
from threads.recognize_record_thread import recognize_thread


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Сбрасываем зависшие задачи
    TaskCleanup.reset_stuck_tasks()
    # Только если используем Nuitka (проверка скомпилированного режима)
    MigrationManager.run_migrations()
    if calls_settings.AUTO_CREATE_TABLES:
        create_calls_tables()
    Logger.info('Generator lifespan at start of app')
    recognize_thread.start()
    register_worker(
        "recognize",
        "Recognition",
        "Recognition worker",
        str(worker_log_path("recognize")),
        recognize_thread.status,
    )

    # Инициализация обработчика задач
    analyze_text_processor = TaskProcessor(max_workers=4)
    analyze_text_processor.start_fetcher(interval=30)
    register_worker(
        "analyze",
        "Analysis",
        "Analysis worker",
        str(worker_log_path("analyze")),
        analyze_text_processor.status,
    )

    if calls_settings.ENABLE_SCHEDULER:
        start_scheduler_thread()

    yield
    # Останавливаем потоки при завершении
    shutdown_scheduler()
    unregister_worker("recognize")
    unregister_worker("analyze")
    recognize_thread.stop()
    analyze_text_processor.shutdown()
    # Clean up the ML entities and release the resources
    Logger.info('Finish lifespan at end of app')


app = FastAPI(
    lifespan=lifespan,
    # root_path must be supplied by the reverse proxy / uvicorn --root-path.
    # Setting it on the app makes Starlette mounts (e.g. /build) return 404.
    docs_url="/docs" if settings.APP_MODE != "production" else None,
    redoc_url="/redoc" if settings.APP_MODE != "production" else None,
    openapi_url="/openapi.json" if settings.APP_MODE != "production" else None
)

# Добавляем middleware если включена IP-фильтрация
if settings.ENABLE_IP_WHITELIST:
    app.add_middleware(IPWhitelistMiddleware)
    print(f"IP whitelist enabled. Allowed IPs: {settings.ALLOWED_IPS}")
else:
    print("IP whitelist is disabled")


@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "whisper-api"}


app.include_router(recordings)
app.include_router(dictionaries)

app.include_router(conversations)
app.include_router(tags)

# Laravel replacement: auth, calls, searches, dashboards, webhooks and Vue UI.
install_calls_web(app)

# your app code here

if __name__ == "__main__":
    uvicorn.run(app, port=8000)
