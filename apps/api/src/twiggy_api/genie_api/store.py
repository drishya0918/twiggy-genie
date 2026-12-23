"""Load and save conversations in short transactions of their own.

A turn can take seconds, so no database connection is held while a model or tool runs.
"""

from __future__ import annotations

import uuid

from pydantic import ValidationError
from sqlalchemy import delete, select

from genie.actions import Taste
from genie.ask_act import Usual
from genie.state import ConversationState
from twiggy_api.db.models import Conversation, User
from twiggy_api.mcp_server.context import tool_session as short_session
from twiggy_api.memory.profile import taste_score
from twiggy_api.memory.service import load_profile


async def latest(user_id: uuid.UUID) -> tuple[uuid.UUID | None, ConversationState]:
    async with short_session() as session:
        row = await session.scalar(
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(Conversation.updated_at.desc())
            .limit(1)
        )
    if row is None:
        return None, ConversationState()
    try:
        return row.id, ConversationState.model_validate(row.state)
    except ValidationError:
        return None, ConversationState()  # written by an older version: start fresh


async def save(
    user_id: uuid.UUID, conversation_id: uuid.UUID | None, state: ConversationState
) -> uuid.UUID:
    data = state.model_dump(mode="json")
    async with short_session() as session:
        row = await session.get(Conversation, conversation_id) if conversation_id else None
        if row is None or row.user_id != user_id:
            row = Conversation(id=uuid.uuid4(), user_id=user_id, state=data)
            session.add(row)
        else:
            row.state = data
        return row.id


async def clear(user_id: uuid.UUID) -> None:
    async with short_session() as session:
        await session.execute(delete(Conversation).where(Conversation.user_id == user_id))


async def preferences(user: User) -> tuple[Taste, Usual | None]:
    """A ranking nudge and the usual dish, from this user's own past orders."""
    async with short_session() as session:
        profile = await load_profile(session, user)
    usual = Usual(**profile.usual.model_dump()) if profile.usual else None
    return lambda dish: taste_score(profile, dish), usual
