from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from calls_web.database import get_session
from calls_web.models import Call
from calls_web.services.speech import sync_call_speech_data
from calls_web.settings import settings

router = APIRouter(prefix="/internal", tags=["internal"])


class RecordingReady(BaseModel):
    recording_id: int


@router.post("/speech/recording-ready")
def recording_ready(
    payload: RecordingReady,
    x_internal_token: str = Header(default=""),
    session: Session = Depends(get_session),
):
    if settings.INTERNAL_TOKEN and x_internal_token != settings.INTERNAL_TOKEN:
        raise HTTPException(status_code=403, detail="Invalid internal token")

    call = session.exec(select(Call).where(Call.speech_id == payload.recording_id)).first()
    if call is None:
        return {"success": False, "reason": "call not found"}

    ok = sync_call_speech_data(session, call)
    session.commit()
    return {"success": ok, "call_id": call.id}
