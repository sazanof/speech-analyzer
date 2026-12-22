import json
import logging
import socket
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse, urlunparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from calls_web.api import analytics, auth, calls, dashboards, directory, internal, logs, notifications, outbound_webhooks, reports, scheduler, searches, speech, users, webhooks, workers
from calls_web.settings import settings

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent

# Кэш автоопределения Vite: чтобы не стучаться в порт на каждый запрос `/`,
# но и подхватывать старт/остановку `npm run dev` за пару секунд.
_DEV_PROBE_TTL = 2.0
_dev_probe_lock = threading.Lock()
_dev_probe_cache: dict[str, tuple[float, str | None]] = {}

_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0", "[::]", "testclient"}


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


def _dev_ports() -> list[int]:
    ports: list[int] = []
    for raw in settings.VITE_DEV_PORTS.replace(";", ",").split(","):
        raw = raw.strip()
        if not raw:
            continue
        try:
            port = int(raw)
        except ValueError:
            logger.warning("Некорректный порт Vite в CALLS_VITE_DEV_PORTS: %s", raw)
            continue
        if 0 < port < 65536 and port not in ports:
            ports.append(port)
    return ports


def _vite_alive(host: str, port: int, timeout: float = 0.3) -> bool:
    """Проверяет, что на порту действительно Vite, а не случайный сервис."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            pass
    except OSError:
        return False
    try:
        url = f"http://{host}:{port}/@vite/client"
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return response.status == 200
    except Exception:  # noqa: BLE001 - любая сетевая ошибка = сервер не Vite
        return False


def _autodetect_dev_server() -> str | None:
    # Гейт по CALLS_APP_ENV, а не по общему is_production: локально часто
    # APP_MODE=production (для авто-миграций), но UI всё равно нужен dev.
    if settings.APP_ENV.lower() == "production" or not settings.VITE_DEV_AUTODETECT:
        return None

    host = settings.VITE_DEV_HOST or "127.0.0.1"
    now = time.monotonic()
    with _dev_probe_lock:
        cached = _dev_probe_cache.get(host)
        if cached and now - cached[0] < _DEV_PROBE_TTL:
            return cached[1]

    detected: str | None = None
    for port in _dev_ports():
        if _vite_alive(host, port):
            detected = f"http://localhost:{port}"
            break

    with _dev_probe_lock:
        previous = _dev_probe_cache.get(host)
        _dev_probe_cache[host] = (now, detected)
    if detected and (previous is None or previous[1] != detected):
        logger.info("Vite dev server обнаружен: %s", detected)
    return detected


def _dev_server_url() -> str | None:
    if settings.VITE_DEV_SERVER:
        return _normalize_dev_url(settings.VITE_DEV_SERVER)

    if settings.VITE_HOT_FILE:
        hot_file = _resolve_path(settings.VITE_HOT_FILE)
        if hot_file.exists():
            url = hot_file.read_text(encoding="utf-8").strip()
            if url:
                return _normalize_dev_url(url)

    return _autodetect_dev_server()


def _dev_server_for_request(url: str, request: Request) -> str:
    """Подменяет loopback-хост на хост из запроса.

    Так модули и HMR-сокет грузятся с того же хоста, с которого открыт UI,
    а не с `localhost` на машине клиента.
    """
    parsed = urlparse(url)
    request_host = request.url.hostname
    if not request_host or request_host in _LOOPBACK_HOSTS:
        return url
    if parsed.hostname not in _LOOPBACK_HOSTS:
        return url
    host = f"[{request_host}]" if ":" in request_host else request_host
    netloc = f"{host}:{parsed.port}" if parsed.port else host
    return urlunparse(parsed._replace(netloc=netloc)).rstrip("/")


def _dev_index_html(dev_server: str) -> str:
    entry = settings.VITE_ENTRY.lstrip("/")
    return (
        "<!doctype html><html lang=\"ru\"><head><meta charset=\"UTF-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<title>{settings.APP_NAME}</title>"
        f"<!-- Vite dev server: {dev_server} --></head><body>"
        "<div id=\"app\"></div>"
        f"<script type=\"module\" src=\"{dev_server}/@vite/client\"></script>"
        f"<script type=\"module\" src=\"{dev_server}/{entry}\"></script>"
        "</body></html>"
    )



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
    app.include_router(analytics.router)
    app.include_router(directory.router)
    app.include_router(reports.router)
    app.include_router(speech.router)
    app.include_router(scheduler.router)
    app.include_router(logs.router)
    app.include_router(workers.router)
    app.include_router(notifications.router)
    app.include_router(outbound_webhooks.router)
    app.include_router(users.router)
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
    def index(request: Request):
        dev_server = _dev_server_url()
        if dev_server:
            return HTMLResponse(
                _dev_index_html(_dev_server_for_request(dev_server, request)),
                headers={"Cache-Control": "no-store"},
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
