import json
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Optional

from calls_web.services.webhook_log import _log_path


def log_files() -> list[dict]:
    path = _log_path()
    if not path.parent.exists():
        return []
    items = []
    for item in sorted(path.parent.glob(f"{path.name}*"), key=lambda p: p.stat().st_mtime, reverse=True):
        if item.is_file():
            stat = item.stat()
            items.append(
                {
                    "name": item.name,
                    "size": stat.st_size,
                    "modified_at": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                }
            )
    return items


def files_for(path: Path) -> list[dict]:
    if not path.parent.exists():
        return []
    items = []
    for item in sorted(path.parent.glob(f"{path.name}*"), key=lambda p: p.stat().st_mtime, reverse=True):
        if item.is_file():
            stat = item.stat()
            items.append(
                {
                    "name": item.name,
                    "size": stat.st_size,
                    "modified_at": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                }
            )
    return items


def tail_lines(path: Path, limit: int = 200) -> list[str]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        return list(deque((line.rstrip("\r\n") for line in handle), maxlen=limit))


def tail_webhooks(
    limit: int = 200,
    event_type: Optional[str] = None,
    status: Optional[str] = None,
    query: Optional[str] = None,
) -> list[dict]:
    path = _log_path()
    if not path.exists():
        return []

    # Keep some extra lines so filters still return a useful tail.
    max_lines = max(limit * 5, 200)
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        lines = deque(handle, maxlen=max_lines)

    result = []
    needle = query.lower() if query else None
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event_type and item.get("event") != event_type:
            continue
        if status and item.get("status") != status:
            continue
        if needle and needle not in line.lower():
            continue
        result.append(item)
    return result[-limit:]
