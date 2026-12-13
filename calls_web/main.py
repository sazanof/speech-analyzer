import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from calls_web.api import auth, calls, dashboards, directory, searches, speech, webhooks
from calls_web.database import create_db_and_tables
from calls_web.scheduler import start_scheduler_thread
from calls_web.settings import settings

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.AUTO_CREATE_TABLES:
        create_db_and_tables()
    if settings.ENABLE_SCHEDULER:
        start_scheduler_thread()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.SESSION_SECRET,
        session_cookie=settings.SESSION_COOKIE,
        max_age=settings.SESSION_MAX_AGE,
        same_site="lax",
        https_only=settings.APP_ENV == "production",
    )

    app.include_router(auth.router)
    app.include_router(webhooks.router)
    app.include_router(calls.router)
    app.include_router(searches.router)
    app.include_router(dashboards.router)
    app.include_router(directory.router)
    app.include_router(speech.router)

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"message": exc.detail, "detail": exc.detail, "success": False},
        )

    @app.get("/health")
    def health():
        return {"status": "healthy", "service": "calls-web"}

    ui_dir = Path(settings.UI_DIR)
    build_dir = ui_dir / "build"
    if build_dir.exists():
        app.mount("/build", StaticFiles(directory=build_dir), name="build")

    @app.get("/")
    def index():
        manifest_file = build_dir / "manifest.json"
        if manifest_file.exists():
            manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
            entry = manifest.get("resources/js/app.js", {})
            js = f"/build/{entry['file']}" if entry.get("file") else None
            css = [f"/build/{item}" for item in entry.get("css", [])]
            if js:
                styles = "".join(f'<link rel="stylesheet" href="{item}">' for item in css)
                return HTMLResponse(
                    "<!doctype html><html lang=\"ru\"><head><meta charset=\"UTF-8\">"
                    "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
                    f"<title>{settings.APP_NAME}</title>{styles}</head><body>"
                    f"<div id=\"app\"></div><script type=\"module\" src=\"{js}\"></script>"
                    "</body></html>"
                )

        index_file = ui_dir / "index.html"
        if index_file.exists():
            return FileResponse(index_file)
        return JSONResponse(
            status_code=503,
            content={"message": "UI is not built. Put the Vue build into calls_web/static."},
        )

    @app.get("/favicon.ico")
    def favicon():
        path = ui_dir / "favicon.ico"
        if path.exists():
            return FileResponse(path)
        raise HTTPException(status_code=404)

    return app


app = create_app()
