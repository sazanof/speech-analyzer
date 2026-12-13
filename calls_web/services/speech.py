import logging
from typing import Any, Optional

import httpx
from sqlmodel import Session

from calls_web.models import Call
from calls_web.settings import settings

logger = logging.getLogger(__name__)


class SpeechAnalyzerError(RuntimeError):
    pass


class SpeechAnalyzerClient:
    def __init__(self, base_url: Optional[str] = None, timeout: Optional[int] = None):
        self.base_url = (base_url or settings.SPEECH_ANALYZER_URL).rstrip("/")
        self.timeout = timeout or settings.SPEECH_TIMEOUT

    def _request(self, method: str, path: str, **kwargs) -> dict:
        url = f"{self.base_url}/{path.lstrip('/')}"
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.request(method, url, **kwargs)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPError as exc:
            raise SpeechAnalyzerError(f"{method} {url} failed: {exc}") from exc

    def health(self) -> dict:
        return self._request("GET", "/health")

    def add_recording(self, path: str) -> dict:
        return self._request("POST", "/recordings", json={"path": path})

    def get_recording(self, recording_id: int) -> dict:
        return self._request("GET", f"/recordings/{recording_id}")

    def get_conversation(self, recording_id: int) -> dict:
        return self._request("GET", f"/conversations/{recording_id}")

    def get_conversation_dictionaries(self, recording_id: int) -> dict:
        return self._request("GET", f"/conversations/{recording_id}/dictionaries")

    def reanalyze(self, recording_id: int) -> dict:
        return self._request("PUT", f"/conversations/{recording_id}")

    def get_dictionaries(self) -> dict:
        return self._request("GET", "/dictionaries")

    def get_dictionary(self, dictionary_id: int) -> dict:
        return self._request("GET", f"/dictionaries/{dictionary_id}")

    def add_dictionary(self, payload: dict) -> dict:
        return self._request("POST", "/dictionaries", json=payload)

    def update_dictionary(self, dictionary_id: int, payload: dict) -> dict:
        return self._request("PATCH", f"/dictionaries/{dictionary_id}", json=payload)

    def delete_dictionary(self, dictionary_id: int) -> dict:
        return self._request("DELETE", f"/dictionaries/{dictionary_id}")


def enqueue_recording(session: Session, call: Call) -> Optional[int]:
    """Queue a call recording and persist the speech-analyzer recording id."""
    if not call.call_record_file or not call.call_record_file.startswith("https://"):
        return None
    if call.is_internal:
        return None
    if (call.call_record_duration or 0) < settings.SPEECH_MIN_DURATION:
        return None

    try:
        response = SpeechAnalyzerClient().add_recording(call.call_record_file)
    except SpeechAnalyzerError as exc:
        logger.warning("Cannot enqueue speech recording for call %s: %s", call.id, exc)
        return None

    data = (response or {}).get("data") or {}
    speech_id = data.get("id") if isinstance(data, dict) else None
    if speech_id:
        call.speech_id = int(speech_id)
        session.add(call)
        session.flush()
    return speech_id


def _conversation_text(lines: list[dict]) -> str:
    parts = []
    for line in lines:
        speaker = "К" if line.get("speaker") == "client" else "О"
        parts.append(
            f"({speaker}: {line.get('start_time')}-{line.get('end_time')}){line.get('text', '')}"
        )
    return "\n".join(parts)


def sync_call_speech_data(session: Session, call: Call) -> bool:
    """Copy transcript and dictionary tags from speech-analyzer into a call."""
    if not call.speech_id:
        return False

    client = SpeechAnalyzerClient()
    try:
        conversation = client.get_conversation(call.speech_id)
        if conversation.get("success") and conversation.get("data"):
            call.conversation = _conversation_text(conversation["data"])
            session.add(call)

        dictionaries = client.get_conversation_dictionaries(call.speech_id)
        data = (dictionaries or {}).get("data") or []
        tags = []
        seen = set()
        for tag in data:
            dictionary_id = tag.get("dictionary_id")
            if dictionary_id in seen:
                continue
            seen.add(dictionary_id)
            tags.append(
                {
                    "dictionary_id": dictionary_id,
                    "dictionary_name": tag.get("dictionary_name"),
                    "dictionary_color": tag.get("dictionary_color"),
                    "dictionary_type": tag.get("dictionary_type"),
                }
            )
        call.tags = tags
        # Unlike the legacy cron, a call without tags is still fully processed.
        call.analyze_finished = True
        session.add(call)
        session.flush()
        return True
    except SpeechAnalyzerError as exc:
        logger.warning("Cannot sync speech data for call %s: %s", call.id, exc)
        return False


def fetch_health() -> dict[str, Any]:
    try:
        return {"success": True, "data": SpeechAnalyzerClient().health()}
    except SpeechAnalyzerError as exc:
        return {"success": False, "message": str(exc)}
