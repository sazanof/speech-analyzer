import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from classes.logger import Logger
from classes.settings import settings

BASE_DIR = Path(__file__).resolve().parent.parent
_loggers: dict[str, logging.Logger] = {}


def worker_log_path(channel: str) -> Path:
    path = Path(settings.WORKER_LOG_DIR) / f"{channel}.log"
    return path if path.is_absolute() else BASE_DIR / path


def _log_path(channel: str) -> Path:
    return worker_log_path(channel)


def _get_logger(channel: str) -> logging.Logger:
    if channel in _loggers:
        return _loggers[channel]
    logger = logging.getLogger(f"worker.{channel}")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if settings.WORKER_LOG_ENABLED:
        path = _log_path(channel)
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            path,
            maxBytes=settings.WORKER_LOG_MAX_BYTES,
            backupCount=settings.WORKER_LOG_BACKUPS,
            encoding="utf-8",
        )
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(threadName)s] %(levelname)s %(message)s")
        )
        logger.addHandler(handler)
    _loggers[channel] = logger
    return logger


def worker_log(channel: str, message: str, level: str = "info") -> None:
    """Write a worker event to both the console and its rotating file."""
    log_method = getattr(Logger, level, Logger.info)
    log_method(f"[{channel}] {message}")
    if settings.WORKER_LOG_ENABLED:
        file_logger = _get_logger(channel)
        getattr(file_logger, level, file_logger.info)(message)
