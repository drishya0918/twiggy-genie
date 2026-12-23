from __future__ import annotations

from fastapi import APIRouter

from twiggy_api.auth.deps import CurrentUser, SessionDep
from twiggy_api.memory.profile import TasteProfile
from twiggy_api.memory.service import load_profile

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.get("/taste")
async def taste(user: CurrentUser, session: SessionDep) -> TasteProfile:
    return await load_profile(session, user)
