import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import HashVerificationError, UnknownHashError

from app.config import Settings
from app.constants import ISSUER
from app.models import User

_HASHER = PasswordHash.recommended()
_DUMMY_HASH = _HASHER.hash("bookmarks-dummy-password")


class InvalidTokenError(Exception):
    pass


def hash_password(password: str) -> str:
    return _HASHER.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _HASHER.verify(password, password_hash)
    except UnknownHashError, HashVerificationError:
        return False


def verify_password_even_if_missing(password: str) -> None:
    """Spend the same hash time when the email is unknown."""
    verify_password(password, _DUMMY_HASH)


def create_access_token(user: User, settings: Settings) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_access_token_minutes),
        "iss": ISSUER,
    }
    encoded = jwt.encode(payload, settings.jwt_secret, algorithm="HS256")
    if isinstance(encoded, bytes):
        return encoded.decode("ascii")
    return encoded


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    try:
        payload: Any = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=["HS256"],
            issuer=ISSUER,
            options={"require": ["exp", "iat", "sub", "iss"]},
        )
    except jwt.PyJWTError as exc:
        raise InvalidTokenError from exc
    if not isinstance(payload, dict) or "sub" not in payload:
        raise InvalidTokenError
    return payload


def user_id_from_payload(payload: dict[str, Any]) -> uuid.UUID:
    try:
        return uuid.UUID(str(payload["sub"]))
    except (ValueError, KeyError) as exc:
        raise InvalidTokenError from exc
