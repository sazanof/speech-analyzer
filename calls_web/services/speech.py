import logging
import time
from typing import Any, Optional

import httpx
from sqlmodel import Session

from calls_web.models import Call
from calls_web.settings import settings

logger = logging.getLogger(__name__)

# Кэш problem_score словарей: нужен, чтобы при синхронизации тегов не
# запрашивать весь список словарей для каждого звонка.
_DICTIONARY_SCORES: dict[int, Optional[int]] = {}
_DICTIONARY_SCORES_AT = 0.0
_DICTIONARY_SCORES_TTL = 300.0


class SpeechAnalyzerError(RuntimeError):
    pass


class SpeechAnalyzerClient:
    def __init__(self, base_url: Optional[str] = None, timeout: Optional[float] = None):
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

    def get_recording_status(self, recording_id: int) -> dict:
        return self._request("GET", f"/recordings/{recording_id}/status")

    def get_recording_statuses(self, recording_ids: list[int]) -> dict:
        return self._request("POST", "/recordings/statuses", json={"ids": recording_ids})

    def get_conversation(self, recording_id: int) -> dict:
        return self._request("GET", f"/conversations/{recording_id}")

    def get_conversation_dictionaries(self, recording_id: int) -> dict:
        return self._request("GET", f"/conversations/{recording_id}/dictionaries")

    def reanalyze(self, recording_id: int) -> dict:
        return self._request("PUT", f"/conversations/{recording_id}")

    def retry_recording(self, recording_id: int) -> dict:
        return self._request("POST", f"/recordings/{recording_id}/retry")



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

    def export_dictionaries(self) -> list:
        return self._request("GET", "/dictionaries/export")

    def import_dictionaries(self, payload: list[dict]) -> dict:
        return self._request("POST", "/dictionaries/import", json=payload)

    def get_terms(self) -> dict:
        return self._request("GET", "/terms")

    def add_term(self, payload: dict) -> dict:
        return self._request("POST", "/terms", json=payload)

    def update_term(self, term_id: int, payload: dict) -> dict:
        return self._request("PATCH", f"/terms/{term_id}", json=payload)

    def delete_term(self, term_id: int) -> dict:
        return self._request("DELETE", f"/terms/{term_id}")

    def preview_term(self, text: str) -> dict:
        return self._request("POST", "/terms/preview", json={"text": text})

    def reanalyze_terms(self, recording_ids: Optional[list[int]] = None) -> dict:
        payload = {"recording_ids": recording_ids} if recording_ids else {}
        return self._request("POST", "/terms/reanalyze", json=payload)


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
        analysis = line.get("analysis") or {}
        text = analysis.get("corrected_text") or line.get("text", "")
        parts.append(
            f"({speaker}: {line.get('start_time')}-{line.get('end_time')}){text}"
        )
    return "\n".join(parts)


def _dictionary_problem_scores(client: "SpeechAnalyzerClient") -> dict[int, Optional[int]]:
    global _DICTIONARY_SCORES, _DICTIONARY_SCORES_AT

    now = time.monotonic()
    if _DICTIONARY_SCORES and now - _DICTIONARY_SCORES_AT < _DICTIONARY_SCORES_TTL:
        return _DICTIONARY_SCORES

    try:
        response = client.get_dictionaries()
    except SpeechAnalyzerError as exc:
        logger.warning("Cannot load dictionaries for tag scores: %s", exc)
        return _DICTIONARY_SCORES

    data = response.get("data") if isinstance(response, dict) else response
    scores: dict[int, Optional[int]] = {}
    if isinstance(data, list):
        for item in data:
            if not isinstance(item, dict):
                continue
            try:
                dictionary_id = int(item.get("id"))
            except (TypeError, ValueError):
                continue
            score = item.get("problem_score")
            scores[dictionary_id] = int(score) if score is not None else None
    _DICTIONARY_SCORES = scores
    _DICTIONARY_SCORES_AT = now
    return scores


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

        scores = _dictionary_problem_scores(client)
        dictionaries = client.get_conversation_dictionaries(call.speech_id)
        data = (dictionaries or {}).get("data") or []
        tags = []
        seen = set()
        for tag in data:
            dictionary_id = tag.get("dictionary_id")
            try:
                dictionary_id = int(dictionary_id)
            except (TypeError, ValueError):
                dictionary_id = None
            if dictionary_id in seen:
                continue
            seen.add(dictionary_id)
            tags.append(
                {
                    "dictionary_id": dictionary_id,
                    "dictionary_name": tag.get("dictionary_name"),
                    "dictionary_color": tag.get("dictionary_color"),
                    "dictionary_type": tag.get("dictionary_type"),
                    "problem_score": scores.get(dictionary_id)
                    if dictionary_id is not None
                    else None,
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


def fetch_speech_statuses(recording_ids: list[int]) -> dict[int, dict]:
    """Пакетно запрашивает статусы записей в speech-analyzer.

    Список звонков не должен падать и тормозить, если анализатор недоступен:
    статус тогда вычисляется по локальным полям (speech_id/analyze_finished).
    """
    ids = sorted({int(item) for item in recording_ids if item})
    if not ids:
        return {}
    try:
        response = SpeechAnalyzerClient(timeout=settings.SPEECH_STATUS_TIMEOUT).get_recording_statuses(ids)
    except SpeechAnalyzerError as exc:
        logger.warning("Cannot fetch speech statuses: %s", exc)
        return {}

    data = (response or {}).get("data") or {}
    statuses: dict[int, dict] = {}
    if not isinstance(data, dict):
        return statuses
    for key, value in data.items():
        try:
            statuses[int(key)] = value
        except (TypeError, ValueError):
            continue
    return statuses


def attach_speech_statuses(items: list[dict]) -> None:
    """Добавляет поле `speech_status` в сериализованные звонки (и related)."""
    speech_ids: list[int] = []

    def collect(rows: list[dict]) -> None:
        for row in rows:
            if row.get("speech_id"):
                speech_ids.append(row["speech_id"])
            collect(row.get("related") or [])

    collect(items)
    statuses = fetch_speech_statuses(speech_ids)

    def fallback(row: dict) -> str:
        if not row.get("speech_id"):
            return "not_queued"
        return "ready" if row.get("analyze_finished") else "unknown"

    def apply(rows: list[dict]) -> None:
        for row in rows:
            info = statuses.get(row.get("speech_id")) if row.get("speech_id") else None
            row["speech_status"] = (info or {}).get("status") or fallback(row)
            apply(row.get("related") or [])

    apply(items)
