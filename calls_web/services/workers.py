import logging
from dataclasses import dataclass
from typing import Callable, Optional

logger = logging.getLogger(__name__)


@dataclass
class WorkerRegistration:
    key: str
    title_key: str
    description_key: str
    log_file: str
    status_provider: Callable[[], dict]


_registry: dict[str, WorkerRegistration] = {}


def register_worker(
    key: str,
    title_key: str,
    description_key: str,
    log_file: str,
    status_provider: Callable[[], dict],
) -> None:
    _registry[key] = WorkerRegistration(
        key=key,
        title_key=title_key,
        description_key=description_key,
        log_file=log_file,
        status_provider=status_provider,
    )


def unregister_worker(key: str) -> None:
    _registry.pop(key, None)


def get_worker(key: str) -> Optional[WorkerRegistration]:
    return _registry.get(key)


def list_workers() -> list[dict]:
    result = []
    for registration in _registry.values():
        try:
            status = registration.status_provider() or {}
        except Exception as exc:  # a broken worker must not break the page
            logger.exception("Worker status failed for %s", registration.key)
            status = {"available": False, "error": str(exc)}
        result.append(
            {
                "key": registration.key,
                "title_key": registration.title_key,
                "description_key": registration.description_key,
                "log_file": registration.log_file,
                **status,
            }
        )
    return result
