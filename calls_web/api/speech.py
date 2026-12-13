from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from calls_web.auth import require_moderator
from calls_web.database import get_session
from calls_web.models import Call, Employee, User
from calls_web.services.speech import (
    SpeechAnalyzerClient,
    SpeechAnalyzerError,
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
    call = _call_or_404(session, call_id)
    try:
        speech = SpeechAnalyzerClient().get_conversation(_speech_id(call))
        # Match Laravel's SuccessResponse wrapper: the Vue drawer expects
        # response.data.data to be the list of utterances.
        return {
            "success": bool(speech.get("success", True)),
            "data": speech,
            "timestamp": datetime.now().isoformat(),
        }
    except SpeechAnalyzerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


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


@router.put("/conversations/{call_id}")
def reanalyze_conversation(
    call_id: int,
    session: Session = Depends(get_session),
    _user: User = Depends(require_moderator),
):
    call = _call_or_404(session, call_id)
    try:
        return SpeechAnalyzerClient().reanalyze(_speech_id(call))
    except SpeechAnalyzerError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/dictionaries")
def get_dictionaries(_user: User = Depends(require_moderator)):
    try:
        return SpeechAnalyzerClient().get_dictionaries()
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


@router.post("/dictionaries")
def add_dictionary(
    payload: dict,
    _user: User = Depends(require_moderator),
):
    try:
        return SpeechAnalyzerClient().add_dictionary(payload)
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
