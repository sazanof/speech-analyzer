"""Политика повторных попыток распознавания.

Сетевые ошибки скачивания записи временные, поэтому их имеет смысл
повторять с задержкой. Ошибки формата/декодирования аудио повторять
бессмысленно — такие записи сразу помечаются FAILED.
"""
from datetime import datetime, timedelta

import requests

from classes.settings import settings

# HTTP-статусы, при которых скачивание записи имеет смысл повторить.
RETRYABLE_HTTP_STATUSES = {408, 425, 429, 500, 502, 503, 504}


class RecognitionError(RuntimeError):
    """Ошибка распознавания с признаком, можно ли её повторять."""

    def __init__(self, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


def is_retryable_recognition_error(error: BaseException) -> bool:
    """Возвращает True для временных сетевых/серверных ошибок."""
    if isinstance(error, RecognitionError):
        return error.retryable

    if isinstance(error, requests.exceptions.HTTPError):
        response = getattr(error, "response", None)
        status = getattr(response, "status_code", None)
        return status in RETRYABLE_HTTP_STATUSES

    if isinstance(
        error,
        (
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError,
            requests.exceptions.ChunkedEncodingError,
        ),
    ):
        return True

    return False


def parse_retry_delays(value: str) -> list[int]:
    """Разбирает строку вида '60,300,900' в список задержек в секундах."""
    delays: list[int] = []
    for raw in str(value or "").split(","):
        raw = raw.strip()
        if not raw:
            continue
        try:
            delay = int(raw)
        except ValueError:
            continue
        if delay >= 0:
            delays.append(delay)
    return delays


def retry_delay_seconds(attempt: int, delays: list[int] | None = None) -> int:
    """Задержка перед следующей попыткой после `attempt`-й (нумерация с 1)."""
    if delays is None:
        delays = parse_retry_delays(settings.RECOGNIZE_RETRY_DELAYS)
    if not delays:
        return 0
    index = min(max(attempt - 1, 0), len(delays) - 1)
    return delays[index]


def plan_recognition_retry(
        attempts: int,
        error: BaseException,
        *,
        now: datetime | None = None,
        max_attempts: int | None = None,
        delays: list[int] | None = None,
) -> datetime | None:
    """Когда повторять задачу после `attempts` выполненных попыток.

    Возвращает None, если ошибка неповторяемая или лимит попыток исчерпан.
    """
    if max_attempts is None:
        max_attempts = settings.RECOGNIZE_MAX_ATTEMPTS
    if attempts >= max(1, max_attempts):
        return None
    if not is_retryable_recognition_error(error):
        return None
    delay = retry_delay_seconds(attempts, delays)
    return (now or datetime.now()) + timedelta(seconds=delay)
