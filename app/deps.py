from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.errors import unauthorized
from app.models import User
from app.security import InvalidTokenError, decode_access_token, user_id_from_payload

bearer_scheme = HTTPBearer(
    auto_error=False, description="JWT from /v1/auth/login or /v1/auth/register"
)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """One session per request. Endpoints that write commit before they return.

    The commit cannot happen here. Dependency teardown runs after the endpoint
    has produced its response, so a unique or foreign key violation raised at
    that point can no longer be turned into application/problem+json: Starlette
    reports "response already started" and the client gets a broken reply.
    """
    factory: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def get_current_user(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise unauthorized("Authentication is required.")
    settings: Settings = request.app.state.settings
    try:
        payload = decode_access_token(credentials.credentials, settings)
        user_id = user_id_from_payload(payload)
    except InvalidTokenError:
        raise unauthorized("The access token is invalid.") from None
    user = await session.get(User, user_id)
    if user is None:
        raise unauthorized("The access token is invalid.")
    return user


SessionDep = Annotated[AsyncSession, Depends(get_session)]
CurrentUser = Annotated[User, Depends(get_current_user)]
