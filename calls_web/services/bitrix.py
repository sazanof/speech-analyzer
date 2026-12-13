import logging
from datetime import datetime
from typing import Optional

import httpx
from sqlmodel import Session, select

from calls_web.models import User
from calls_web.settings import settings

logger = logging.getLogger(__name__)


class BitrixError(RuntimeError):
    pass


class BitrixClient:
    def __init__(self):
        self.url = settings.B24_WEBHOOK.rstrip("/") + "/"
        self.verify = settings.B24_VERIFY_SSL

    def call(self, method: str, payload: Optional[dict] = None) -> dict:
        if not settings.B24_WEBHOOK:
            raise BitrixError("B24_WEBHOOK is not configured")
        try:
            with httpx.Client(timeout=30, verify=self.verify) as client:
                response = client.post(f"{self.url}{method}", json=payload or {})
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPError as exc:
            raise BitrixError(f"{method} failed: {exc}") from exc
        if "error" in data:
            raise BitrixError(f"{method} failed: {data['error']}")
        return data

    def sync_users(self, session: Session) -> dict:
        start = 0
        updated = 0
        while True:
            data = self.call("user.get", {"start": start})
            result = data.get("result") or []
            for item in result:
                email = item.get("EMAIL")
                if not email:
                    continue
                user = session.exec(select(User).where(User.email == email)).first()
                if user is None:
                    continue
                user.bitrix_id = int(item["ID"]) if item.get("ACTIVE") else None
                session.add(user)
                updated += 1
            total = int(data.get("total") or 0)
            start += 50
            if start >= total or not result:
                break
        session.commit()
        logger.info("Bitrix users synced: %s", updated)
        return {"updated": updated}

    def add_task(
        self,
        *,
        title: str,
        description: str,
        created_by: int,
        responsible_by: int,
        deadline: datetime,
    ) -> dict:
        return self.call(
            "tasks.task.add",
            {
                "fields": {
                    "TITLE": title,
                    "DESCRIPTION": description,
                    "CREATED_BY": created_by,
                    "RESPONSIBLE_ID": responsible_by,
                    "DEADLINE": deadline.strftime("%Y-%m-%dT%H:%M:%S"),
                }
            },
        )
