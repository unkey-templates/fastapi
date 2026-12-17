from fastapi import APIRouter, Request
from sqlalchemy import select

from app.config import Settings
from app.deps import CurrentUser, SessionDep
from app.errors import conflict, unauthorized
from app.models import User
from app.schemas import LoginRequest, TokenResponse, UserCreate, UserRead
from app.security import (
    create_access_token,
    hash_password,
    verify_password,
    verify_password_even_if_missing,
)

router = APIRouter(prefix="/v1/auth", tags=["Auth"])


def _token_response(user: User, settings: Settings) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(user, settings), user=UserRead.model_validate(user)
    )


@router.post("/register", status_code=201)
async def register(body: UserCreate, request: Request, session: SessionDep) -> TokenResponse:
    email = str(body.email).lower()
    existing = await session.scalar(select(User).where(User.email == email))
    if existing is not None:
        raise conflict("An account with this email already exists.")
    local = email.split("@", 1)[0].strip()[:80] or "reader"
    user = User(
        email=email,
        password_hash=hash_password(body.password),
        display_name=body.display_name or local,
    )
    session.add(user)
    await session.commit()
    settings: Settings = request.app.state.settings
    return _token_response(user, settings)


@router.post("/login")
async def login(body: LoginRequest, request: Request, session: SessionDep) -> TokenResponse:
    email = str(body.email).lower()
    user = await session.scalar(select(User).where(User.email == email))
    if user is None:
        verify_password_even_if_missing(body.password)
        raise unauthorized("Invalid email or password.")
    if not verify_password(body.password, user.password_hash):
        raise unauthorized("Invalid email or password.")
    settings: Settings = request.app.state.settings
    return _token_response(user, settings)


@router.get("/me")
async def me(user: CurrentUser) -> UserRead:
    return UserRead.model_validate(user)
