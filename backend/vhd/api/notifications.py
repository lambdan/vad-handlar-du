"""Pushover settings: notified when the import folder picks up a receipt."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..services import notify
from .deps import current_user

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


class PushoverKeys(BaseModel):
    token: str = Field("", max_length=64)
    user: str = Field("", max_length=64)


def _json(u: User) -> dict:
    return {"token": u.pushover_token or "", "user": u.pushover_user or "",
            "enabled": notify.enabled(u)}


@router.get("")
def get_settings(user: User = Depends(current_user)):
    return _json(user)


@router.put("")
def save_settings(body: PushoverKeys, user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    user.pushover_token = body.token.strip() or None
    user.pushover_user = body.user.strip() or None
    db.add(user)
    db.commit()
    return _json(user)


@router.post("/test")
def send_test(user: User = Depends(current_user)):
    if not notify.enabled(user):
        raise HTTPException(400, "Fyll i och spara båda nycklarna först")
    try:
        notify.send(user, "vad handlar du?", "Testnotis: det fungerar!")
    except notify.NotifyError as e:
        raise HTTPException(400, f"Pushover svarade: {e}") from e
    return {"ok": True}
