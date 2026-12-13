from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from calls_web.auth import require_admin
from calls_web.models import User
from calls_web.services.logs import files_for, tail_lines
from calls_web.services.workers import get_worker, list_workers

router = APIRouter(prefix="/admin/workers", tags=["workers"])


def _worker_or_404(key: str):
    worker = get_worker(key)
    if worker is None:
        raise HTTPException(status_code=404, detail="Worker not found")
    return worker


@router.get("")
def workers(_user: User = Depends(require_admin)):
    return list_workers()


@router.get("/{key}")
def worker(key: str, _user: User = Depends(require_admin)):
    registration = _worker_or_404(key)
    return {
        "key": registration.key,
        "title_key": registration.title_key,
        "description_key": registration.description_key,
        "log_file": registration.log_file,
        **(registration.status_provider() or {}),
    }


@router.get("/{key}/logs")
def worker_logs(
    key: str,
    limit: int = 200,
    _user: User = Depends(require_admin),
):
    registration = _worker_or_404(key)
    path = Path(registration.log_file)
    limit = max(1, min(limit, 2000))
    return {
        "worker": key,
        "log_file": str(path),
        "items": tail_lines(path, limit=limit),
        "files": files_for(path),
    }


@router.get("/{key}/files")
def worker_log_files(key: str, _user: User = Depends(require_admin)):
    registration = _worker_or_404(key)
    return files_for(Path(registration.log_file))
