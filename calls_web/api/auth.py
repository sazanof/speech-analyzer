from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlmodel import Session

from calls_web.auth import authenticate, get_current_user
from calls_web.database import get_session
from calls_web.models import User

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str
    remember: bool = False
    auth_mode: str = "auto"


def _user_payload(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "username": user.username,
        "firstname": user.firstname,
        "lastname": user.lastname,
        "department": user.department,
        "position": user.position,
        "phone": user.phone,
        "is_moderator": bool(user.is_moderator),
        "is_admin": bool(user.is_admin),
        "bitrix_id": user.bitrix_id,
    }


@router.get("/check")
def check(request: Request, user: User = Depends(get_current_user)):
    return {"success": True, "user": _user_payload(user), "authenticated": True}


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    session: Session = Depends(get_session),
):
    user = authenticate(
        session, payload.username, payload.password, auth_mode=payload.auth_mode
    )
    if not (user.is_moderator or user.is_admin):
        raise HTTPException(
            status_code=403,
            detail="Нет доступа. Обратитесь к администратору.",
        )
    request.session["user_id"] = user.id
    request.session["remember"] = payload.remember
    return {"success": True, "user": _user_payload(user), "authenticated": True}


@router.get("/logout")
def logout(request: Request):
    request.session.clear()
    return {"success": True}


@router.post("/logout")
def logout_post(request: Request):
    request.session.clear()
    return {"success": True}
