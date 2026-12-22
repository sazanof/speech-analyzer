from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from calls_web.auth import require_moderator
from calls_web.database import get_session
from calls_web.models import Call, Employee, User
from calls_web.services.calls import serialize_call
from calls_web.services.speech import (
    SpeechAnalyzerClient,
    SpeechAnalyzerError,
    attach_speech_statuses,
    enqueue_recording,
    fetch_health,
)

router = APIRouter(prefix="/admin/speech", tags=["speech"])


def _call_or_404(session: Session, call_id: int) -> Call:
    call = session.get(Call, call_id)
    if call is None:
        raise HTTPException(status_code=404, detail="Call not found")
    return call


def _speech_id(call: Call) -> int:
    if not call.speech_id:
        raise HTTPException(status_code=404, detail="Conversation not found yet")
    return call.speech_id


@router.get("/health")
def health(_user: User = Depends(require_moderator)):
    return fetch_health()


@router.get("/recordings/{call_id}")
def get_recording(
    call_id: int,
    session: Session = Depends(get_session),
    _user: User = Depends(require_moderator),
):
    call = _call_or_404(session, call_id)
    try:
        return SpeechAnalyzerClient().get_recording(_speech_id(call))
    except SpeechAnalyzerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/recordings/{call_id}")
def add_recording(
    call_id: int,
    session: Session = Depends(get_session),
    _user: User = Depends(require_moderator),
):
    call = _call_or_404(session, call_id)
    employee = session.get(Employee, call.employee_id) if call.employee_id else None
    if employee is not None and not employee.transcribe:
        return {"success": True, "data": None}
    speech_id = enqueue_recording(session, call)
    session.commit()
    if speech_id is None:
        return {"success": False, "data": None}
    return {"success": True, "data": {"id": speech_id}}


@router.get("/conversations/{call_id}")
def get_conversation(
    call_id: int,
    session: Session = Depends(get_session),
    _user: User = Depends(require_moderator),
):
    """Карточка звонка + расшифровка (если уже готова).

    Раньше роут отдавал только ответ speech-analyzer и падал, если записи
    ещё нет в очереди. Теперь всегда возвращает детали звонка, статус и —
    при наличии — реплики для отрисовки диалога.
    """
    call = _call_or_404(session, call_id)
    call_data = serialize_call(session, call, include_related=False)
    attach_speech_statuses([call_data])

    conversation: list = []
    speech_error = None
    if call.speech_id:
        try:
            speech = SpeechAnalyzerClient().get_conversation(call.speech_id)
            payload = speech.get("data") if isinstance(speech, dict) else None
            if isinstance(payload, list):
                conversation = payload
            elif isinstance(payload, dict) and isinstance(payload.get("data"), list):
                conversation = payload["data"]
        except SpeechAnalyzerError as exc:
            speech_error = str(exc)

    return {
        "success": True,
        "data": {
            "call": call_data,
            "conversation": conversation,
            "has_conversation": bool(conversation),
            "speech_status": call_data.get("speech_status", "not_queued"),
            "recording_id": call.speech_id,
            "speech_error": speech_error,
        },
        "timestamp": datetime.now().isoformat(),
    }


@router.get("/conversations/{call_id}/dictionaries")
def get_conversation_dictionaries(
    call_id: int,
    session: Session = Depends(get_session),
    _user: User = Depends(require_moderator),
):
    call = _call_or_404(session, call_id)
    try:
        speech = SpeechAnalyzerClient().get_conversation_dictionaries(_speech_id(call))
        return {
            "success": bool(speech.get("success", True)),
            "data": speech,
            "timestamp": datetime.now().isoformat(),
        }
    except SpeechAnalyzerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/conversations/{call_id}/status")
def get_conversation_status(
    call_id: int,
    session: Session = Depends(get_session),
    _user: User = Depends(require_moderator),
):
    call = _call_or_404(session, call_id)
    if not call.speech_id:
        return {
            "success": True,
            "data": {
                "recording_id": None,
                "status": "not_queued",
                "queued": False,
                "reason": "not_queued",
            },
        }
    try:
        return SpeechAnalyzerClient().get_recording_status(call.speech_id)
    except SpeechAnalyzerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.put("/conversations/{call_id}")
def reanalyze_conversation(
    call_id: int,
    session: Session = Depends(get_session),
    _user: User = Depends(require_moderator),
):
    call = _call_or_404(session, call_id)
    if not call.speech_id:
        return {
            "success": False,
            "data": {
                "queued": False,
                "status": "not_queued",
                "reason": "not_queued",
            },
        }
    try:
        result = SpeechAnalyzerClient().reanalyze(call.speech_id)
        if not isinstance(result, dict):
            result = {"success": True, "data": {"queued": True}}
        result.setdefault("data", {})
        return result
    except SpeechAnalyzerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/conversations/{call_id}/retry")
def retry_speech_recognition(
    call_id: int,
    session: Session = Depends(get_session),
    _user: User = Depends(require_moderator),
):
    """Повторяет распознавание записи, упавшей с ошибкой."""
    call = _call_or_404(session, call_id)
    if not call.speech_id:
        return {
            "success": False,
            "data": {
                "queued": False,
                "status": "not_queued",
                "reason": "not_queued",
            },
        }
    try:
        result = SpeechAnalyzerClient().retry_recording(call.speech_id)
        if not isinstance(result, dict):
            result = {"success": True, "data": {"queued": True, "status": "new"}}
        result.setdefault("data", {})
        return result
    except SpeechAnalyzerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/dictionaries")
def get_dictionaries(_user: User = Depends(require_moderator)):
    try:
        return SpeechAnalyzerClient().get_dictionaries()
    except SpeechAnalyzerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/dictionaries/export")
def export_dictionaries(_user: User = Depends(require_moderator)):
    try:
        return SpeechAnalyzerClient().export_dictionaries()
    except SpeechAnalyzerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/dictionaries/import")
def import_dictionaries(
    payload: list[dict],
    _user: User = Depends(require_moderator),
):
    try:
        return SpeechAnalyzerClient().import_dictionaries(payload)
    except SpeechAnalyzerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/dictionaries")
def add_dictionary(
    payload: dict,
    _user: User = Depends(require_moderator),
):
    try:
        return SpeechAnalyzerClient().add_dictionary(payload)
    except SpeechAnalyzerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/dictionaries/{dictionary_id}")
def get_dictionary(
    dictionary_id: int,
    _user: User = Depends(require_moderator),
):
    try:
        return SpeechAnalyzerClient().get_dictionary(dictionary_id)
    except SpeechAnalyzerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.patch("/dictionaries/{dictionary_id}")
def update_dictionary(
    dictionary_id: int,
    payload: dict,
    _user: User = Depends(require_moderator),
):
    try:
        return SpeechAnalyzerClient().update_dictionary(dictionary_id, payload)
    except SpeechAnalyzerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.delete("/dictionaries/{dictionary_id}")
def delete_dictionary(
    dictionary_id: int,
    _user: User = Depends(require_moderator),
):
    try:
        return SpeechAnalyzerClient().delete_dictionary(dictionary_id)
    except SpeechAnalyzerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/terms")
def get_terms(_user: User = Depends(require_moderator)):
    try:
        return SpeechAnalyzerClient().get_terms()
    except SpeechAnalyzerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/terms/preview")
def preview_terms(payload: dict, _user: User = Depends(require_moderator)):
    try:
        return SpeechAnalyzerClient().preview_term(payload.get("text", ""))
    except SpeechAnalyzerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/terms/reanalyze")
def reanalyze_terms(payload: dict | None = None, _user: User = Depends(require_moderator)):
    try:
        recording_ids = (payload or {}).get("recording_ids")
        return SpeechAnalyzerClient().reanalyze_terms(recording_ids)
    except SpeechAnalyzerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/terms")
def add_term(payload: dict, _user: User = Depends(require_moderator)):
    try:
        return SpeechAnalyzerClient().add_term(payload)
    except SpeechAnalyzerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.patch("/terms/{term_id}")
def update_term(term_id: int, payload: dict, _user: User = Depends(require_moderator)):
    try:
        return SpeechAnalyzerClient().update_term(term_id, payload)
    except SpeechAnalyzerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.delete("/terms/{term_id}")
def delete_term(term_id: int, _user: User = Depends(require_moderator)):
    try:
        return SpeechAnalyzerClient().delete_term(term_id)
    except SpeechAnalyzerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
