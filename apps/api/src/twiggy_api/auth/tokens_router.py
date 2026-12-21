from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from twiggy_api.auth.api_tokens import create_api_token, revoke_api_token
from twiggy_api.auth.deps import CurrentUser, SessionDep
from twiggy_api.auth.tokens import now
from twiggy_api.db.models import ApiToken

router = APIRouter(prefix="/api/tokens", tags=["api tokens"])


class TokenCreateIn(BaseModel):
    name: str = Field(default="MCP client", min_length=1, max_length=80)
    expires_in_days: int | None = Field(default=90, ge=1, le=365)


class TokenInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    prefix: str
    scopes: list[str]
    created_at: datetime
    expires_at: datetime | None
    last_used_at: datetime | None
    revoked_at: datetime | None


class TokenCreated(TokenInfo):
    token: str = Field(description="Shown once. Store it now; only its hash is kept.")


@router.post("", response_model=TokenCreated, status_code=status.HTTP_201_CREATED)
async def create_token(body: TokenCreateIn, user: CurrentUser, session: SessionDep) -> TokenCreated:
    expires = now() + timedelta(days=body.expires_in_days) if body.expires_in_days else None
    row, plaintext = await create_api_token(session, user.id, name=body.name, expires_at=expires)
    await session.refresh(row)
    return TokenCreated(**TokenInfo.model_validate(row).model_dump(), token=plaintext)


@router.get("", response_model=list[TokenInfo])
async def list_tokens(user: CurrentUser, session: SessionDep) -> list[ApiToken]:
    rows = await session.scalars(
        select(ApiToken).where(ApiToken.user_id == user.id).order_by(ApiToken.created_at.desc())
    )
    return list(rows)


@router.delete("/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_token(token_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> None:
    await revoke_api_token(session, user.id, token_id)
