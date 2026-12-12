from __future__ import annotations

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import User
from ..services import auth
from ..services.reset import factory_reset
from .deps import COOKIE, current_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


class Credentials(BaseModel):
    username: str
    password: str


class PasswordChange(BaseModel):
    current_password: str
    new_password: str


def _user_json(u: User) -> dict:
    return {"id": u.id, "username": u.username}


def _set_cookie(resp: Response, token: str) -> None:
    resp.set_cookie(COOKIE, token, httponly=True, samesite="lax", secure=settings.cookie_secure,
                    max_age=settings.session_days * 86400, path="/")


@router.get("/status")
def status(db: Session = Depends(get_db)):
    return {"needs_setup": auth.user_count(db) == 0}


@router.post("/setup")
def setup(body: Credentials, resp: Response, db: Session = Depends(get_db)):
    """Create the account. Only possible once: there is one account per instance."""
    db.execute(select(User.id).with_for_update().limit(1))
    if auth.user_count(db) > 0:
        raise HTTPException(403, "Kontot är redan skapat")
    try:
        user = auth.create_user(db, body.username, body.password)
    except auth.AuthError as e:
        raise HTTPException(400, str(e)) from e
    token = auth.create_session(db, user)
    db.commit()
    _set_cookie(resp, token)
    return _user_json(user)


@router.post("/login")
def login(body: Credentials, resp: Response, db: Session = Depends(get_db)):
    user = auth.authenticate(db, body.username, body.password)
    if user is None:
        raise HTTPException(401, "Fel användarnamn eller lösenord")
    token = auth.create_session(db, user)
    db.commit()
    _set_cookie(resp, token)
    return _user_json(user)


@router.post("/logout")
def logout(resp: Response, db: Session = Depends(get_db),
           token: str | None = Cookie(None, alias=COOKIE)):
    auth.end_session(db, token)
    db.commit()
    resp.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return _user_json(user)


@router.post("/password")
def change_password(body: PasswordChange, resp: Response, user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    if auth.authenticate(db, user.username, body.current_password) is None:
        raise HTTPException(400, "Nuvarande lösenord stämmer inte")
    try:
        auth.set_password(user, body.new_password)
    except auth.AuthError as e:
        raise HTTPException(400, str(e)) from e
    db.add(user)
    auth.end_all_sessions(db, user.id)
    token = auth.create_session(db, user)
    db.commit()
    _set_cookie(resp, token)
    return {"ok": True}


class ResetBody(BaseModel):
    password: str


@router.post("/factory-reset")
def reset(body: ResetBody, resp: Response, user: User = Depends(current_user),
          db: Session = Depends(get_db)):
    """Delete everything, the account included."""
    if auth.authenticate(db, user.username, body.password) is None:
        raise HTTPException(400, "Fel lösenord")
    db.close()
    factory_reset()
    resp.delete_cookie(COOKIE, path="/")
    return {"ok": True}
