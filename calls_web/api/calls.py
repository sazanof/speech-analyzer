from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlmodel import Session

from calls_web.auth import require_moderator
from calls_web.database import get_session
from calls_web.models import Call, User
from calls_web.services.calls import chart_data, get_calls, paginated_calls, serialize_call
from calls_web.services.export import build_calls_xlsx
from calls_web.services.pdf import build_call_pdf

router = APIRouter(prefix="/admin", tags=["calls"])


class CommentPayload(BaseModel):
    comment: str | None = None


@router.post("/calls")
def list_calls(
    payload: dict,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    try:
        return paginated_calls(session, user, payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/calls/download")
def download_calls(
    payload: dict,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    payload = {**payload, "page": 1, "limit": 100000}
    try:
        calls, _search, _total = get_calls(session, user, payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    content = build_calls_xlsx(session, calls)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="calls.xlsx"'},
    )


@router.get("/calls/{call_id}/pdf")
def download_call_pdf(
    call_id: int,
    session: Session = Depends(get_session),
    _user: User = Depends(require_moderator),
):
    call = session.get(Call, call_id)
    if call is None:
        raise HTTPException(status_code=404, detail="Call not found")
    content = build_call_pdf(session, call)
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="call-{call.id}.pdf"'},
    )


@router.post("/calls/{call_id}")
def save_call(
    call_id: int,
    payload: CommentPayload,
    session: Session = Depends(get_session),
    _user: User = Depends(require_moderator),
):
    call = session.get(Call, call_id)
    if call is None:
        raise HTTPException(status_code=404, detail="Call not found")
    call.comment = payload.comment
    session.add(call)
    session.commit()
    session.refresh(call)
    return serialize_call(session, call, include_related=False)


@router.post("/charts")
def charts(
    payload: dict,
    session: Session = Depends(get_session),
    user: User = Depends(require_moderator),
):
    try:
        return chart_data(session, user, payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
