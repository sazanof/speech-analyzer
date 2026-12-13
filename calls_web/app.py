import json
import logging
from pathlib import Path
from urllib.parse import urlparse, urlunparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from calls_web.api import auth, calls, dashboards, directory, internal, logs, scheduler, searches, speech, webhooks, workers
from calls_web.settings import settings

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent


def _resolve_path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else BASE_DIR / path


def _normalize_dev_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.hostname in ("0.0.0.0", "::", "[::]"):
        host = "localhost"
        netloc = f"{host}:{parsed.port}" if parsed.port else host
        parsed = parsed._replace(netloc=netloc)
    return urlunparse(parsed).rstrip("/")


def _dev_server_url() -> str | None:
    if settings.VITE_DEV_SERVER:
        return _normalize_dev_url(settings.VITE_DEV_SERVER)

    if settings.VITE_HOT_FILE:
        hot_file = _resolve_path(settings.VITE_HOT_FILE)
        if hot_file.exists():
            url = hot_file.read_text(encoding="utf-8").strip()
            return _normalize_dev_url(url) if url else None
    return None


def install(app: FastAPI) -> FastAPI:
    """Attach calls-web routes, session auth and the compiled Vue SPA."""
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
    app.include_router(scheduler.router)
    app.include_router(logs.router)
    app.include_router(workers.router)
    app.include_router(internal.router)

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"message": exc.detail, "detail": exc.detail, "success": False},
        )

    ui_dir = _resolve_path(settings.UI_DIR)
    build_dir = ui_dir / "build"
    if build_dir.exists():
        app.mount("/build", StaticFiles(directory=build_dir), name="build")
    else:
        logger.warning("Vue build directory not found: %s", build_dir)

    @app.get("/")
    def index():
        dev_server = _dev_server_url()
        if dev_server:
            entry = settings.VITE_ENTRY.lstrip("/")
            return HTMLResponse(
                "<!doctype html><html lang=\"ru\"><head><meta charset=\"UTF-8\">"
                "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
                f"<title>{settings.APP_NAME}</title></head><body>"
                "<div id=\"app\"></div>"
                f"<script type=\"module\" src=\"{dev_server}/@vite/client\"></script>"
                f"<script type=\"module\" src=\"{dev_server}/{entry}\"></script>"
                "</body></html>"
            )

        manifest_file = build_dir / "manifest.json"
        if manifest_file.exists():
            manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
            # Vite 5+ with an index.html entry uses "index.html" as the manifest key.
            entry = manifest.get("resources/js/app.js") or manifest.get("index.html") or {}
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
