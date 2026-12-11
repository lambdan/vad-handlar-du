from __future__ import annotations

from fastapi import Cookie, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..services import auth

COOKIE = "vhd_session"


def current_user(db: Session = Depends(get_db), token: str | None = Cookie(None, alias=COOKIE)) -> User:
    user = auth.user_for_token(db, token)
    if user is None:
        raise HTTPException(401, "Inte inloggad")
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(403, "Kräver administratör")
    return user
