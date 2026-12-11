from __future__ import annotations

import hashlib
import re
import secrets
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import User, UserSession

_ph = PasswordHasher()
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.\-åäöÅÄÖ]{2,64}$")
# Verified against when the username doesn't exist, so timing doesn't leak which names exist.
_DUMMY_HASH = _ph.hash("not-a-real-password")


class AuthError(ValueError):
    pass


def validate_new(username: str, password: str) -> None:
    if not USERNAME_RE.match(username):
        raise AuthError("Användarnamnet måste vara 2–64 tecken: bokstäver, siffror, . _ -")
    if len(password) < 8:
        raise AuthError("Lösenordet måste vara minst 8 tecken")


def create_user(db: Session, username: str, password: str) -> User:
    username = username.strip()
    validate_new(username, password)
    if db.scalar(select(User).where(func.lower(User.username) == username.lower())):
        raise AuthError("Användarnamnet är upptaget")
    user = User(username=username, password_hash=_ph.hash(password))
    db.add(user)
    db.flush()
    return user


def the_user(db: Session) -> User | None:
    """The instance's account (one per instance; run another instance for another person)."""
    return db.scalar(select(User).order_by(User.id).limit(1))


def user_count(db: Session) -> int:
    return db.scalar(select(func.count(User.id))) or 0


def authenticate(db: Session, username: str, password: str) -> User | None:
    user = db.scalar(select(User).where(func.lower(User.username) == username.strip().lower()))
    try:
        _ph.verify(user.password_hash if user else _DUMMY_HASH, password)
    except (VerifyMismatchError, InvalidHashError):
        return None
    if user is None:
        return None
    if _ph.check_needs_rehash(user.password_hash):
        user.password_hash = _ph.hash(password)
    return user


def set_password(user: User, password: str) -> None:
    validate_new(user.username, password)
    user.password_hash = _ph.hash(password)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    db.add(UserSession(token_hash=_hash_token(token), user_id=user.id,
                       expires_at=datetime.now(UTC) + timedelta(days=settings.session_days)))
    db.execute(delete(UserSession).where(UserSession.expires_at < datetime.now(UTC)))
    return token


def user_for_token(db: Session, token: str | None) -> User | None:
    if not token:
        return None
    s = db.get(UserSession, _hash_token(token))
    if s is None or s.expires_at < datetime.now(UTC):
        return None
    return s.user


def end_session(db: Session, token: str | None) -> None:
    if token:
        db.execute(delete(UserSession).where(UserSession.token_hash == _hash_token(token)))


def end_all_sessions(db: Session, user_id: int) -> None:
    db.execute(delete(UserSession).where(UserSession.user_id == user_id))
