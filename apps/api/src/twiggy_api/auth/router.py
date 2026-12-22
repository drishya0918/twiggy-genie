from __future__ import annotations

from fastapi import APIRouter, status
from sqlalchemy import select

from twiggy_api.auth import passwords
from twiggy_api.auth.deps import CurrentUser, SessionDep
from twiggy_api.auth.schemas import LoginIn, RefreshIn, SignupIn, TokenOut, UserOut
from twiggy_api.auth.tokens import (
    TokenPair,
    issue_token_pair,
    revoke_family,
    rotate_refresh_token,
    sha256_hex,
)
from twiggy_api.db.models import Profile, RefreshToken, User
from twiggy_api.errors import ApiError

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _pair(p: TokenPair) -> TokenOut:
    return TokenOut(
        access_token=p.access_token, expires_in=p.expires_in, refresh_token=p.refresh_token
    )


@router.post("/signup", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
async def signup(body: SignupIn, session: SessionDep) -> TokenOut:
    email = body.email.lower()
    problems = passwords.password_problems(body.password, email=email)
    if problems:
        raise ApiError(
            422, "WEAK_PASSWORD", " ".join(problems), hint="Choose a longer, less common password."
        )
    if await session.scalar(select(User.id).where(User.email == email)):
        raise ApiError(
            409,
            "EMAIL_TAKEN",
            "An account with this email already exists.",
            hint="Log in instead, or use another email.",
        )
    user = User(
        email=email,
        password_hash=passwords.hash_password(body.password),
        display_name=body.display_name,
    )
    session.add(user)
    await session.flush()
    session.add(Profile(user_id=user.id))
    return _pair(await issue_token_pair(session, user.id))


@router.post("/login", response_model=TokenOut)
async def login(body: LoginIn, session: SessionDep) -> TokenOut:
    user = await session.scalar(select(User).where(User.email == body.email.lower()))
    # Always run one Argon2 verify so response time doesn't reveal whether the email exists.
    ok = passwords.verify_password(
        user.password_hash if user else passwords.DUMMY_HASH, body.password
    )
    if user is None or not ok:
        raise ApiError(
            401,
            "BAD_CREDENTIALS",
            "Email or password is incorrect.",
            hint="Check both and try again, or sign up.",
        )
    if passwords.needs_rehash(user.password_hash):
        user.password_hash = passwords.hash_password(body.password)
    return _pair(await issue_token_pair(session, user.id))


@router.post("/refresh", response_model=TokenOut)
async def refresh(body: RefreshIn, session: SessionDep) -> TokenOut:
    return _pair(await rotate_refresh_token(session, body.refresh_token))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(body: RefreshIn, session: SessionDep) -> None:
    row = await session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == sha256_hex(body.refresh_token))
    )
    if row is not None:
        await revoke_family(session, row.family_id)


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser) -> User:
    return user
