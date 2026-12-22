"""Business rules for accounts and tokens. REST and (later) MCP both call these functions."""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import ApiToken, User

TOKEN_LIFETIME = timedelta(days=30)
hasher = PasswordHasher()  # Argon2id: slow on purpose, salted automatically


class EmailTaken(Exception):
    pass


def create_user(session: Session, *, password: str | None = None, **fields) -> User:
    user = User(password_hash=hasher.hash(password) if password else None, **fields)
    session.add(user)
    try:
        session.flush()  # assigns user.id; the unique email is checked here
    except IntegrityError:
        session.rollback()
        raise EmailTaken()
    return user


def authenticate(session: Session, email: str, password: str) -> User | None:
    user = session.scalar(select(User).where(User.email == email))
    if user is None or user.password_hash is None:
        return None
    try:
        hasher.verify(user.password_hash, password)
    except VerifyMismatchError:
        return None
    return user


def _hash_token(token: str) -> str:
    # A fast hash is fine here: the token is 256 random bits, so it cannot be guessed.
    return hashlib.sha256(token.encode()).hexdigest()


def issue_token(session: Session, user: User) -> str:
    """Return a new token. This is the only moment the real value exists on the server."""
    token = secrets.token_urlsafe(32)
    session.add(ApiToken(token_hash=_hash_token(token), user_id=user.id,
                         expires_at=datetime.now(timezone.utc) + TOKEN_LIFETIME))
    return token


def user_for_token(session: Session, token: str) -> User | None:
    return session.scalar(
        select(User)
        .join(ApiToken, ApiToken.user_id == User.id)
        .where(ApiToken.token_hash == _hash_token(token),
               ApiToken.expires_at > datetime.now(timezone.utc))
    )
