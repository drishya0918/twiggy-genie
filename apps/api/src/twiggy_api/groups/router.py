"""/api/groups. Friends join with the link alone, so what the link shows is kept small:
first names, never anyone's diet or allergies. Only the host sees those."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, status
from pydantic import BaseModel, Field, StringConstraints

from twiggy_api.auth.deps import CurrentUser, SessionDep
from twiggy_api.db.models import Diet, OrderGroup, Profile, User
from twiggy_api.errors import ApiError
from twiggy_api.groups import service
from twiggy_api.policy.ontology import resolve_user_allergens

router = APIRouter(prefix="/api/groups", tags=["groups"])
Code = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{8,32}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]


class MemberOut(BaseModel):
    id: uuid.UUID
    name: str
    diet: Diet
    allergens: list[str]


class GroupOut(BaseModel):
    code: str
    expires_at: datetime
    members: list[MemberOut]
    # Everything the whole order will avoid, the host's own allergies included.
    avoiding: list[str]


class InviteOut(BaseModel):
    host: str
    names: list[str]


class JoinIn(BaseModel):
    name: Name
    diet: Diet
    allergens: list[str] = Field(default_factory=list, max_length=20)


class JoinedOut(BaseModel):
    # Known only to this friend, so it works as the key to their own share.
    member_id: uuid.UUID


class MyShareOut(BaseModel):
    """Null fields until the host has chosen a place."""

    restaurant: str | None = None
    dish: str | None = None
    total_paise: int | None = None


class PickOut(BaseModel):
    member: str
    dish_id: str
    dish: str


class PlanOut(BaseModel):
    restaurant_id: str
    restaurant: str
    picks: list[PickOut]


async def _view(session: SessionDep, host: User, group: OrderGroup) -> GroupOut:
    profile = await session.get(Profile, host.id)
    avoiding = {a for m in group.members for a in m.allergens} | set(
        profile.allergens if profile else []
    )
    return GroupOut(
        code=group.code,
        expires_at=group.expires_at,
        members=[MemberOut.model_validate(m, from_attributes=True) for m in group.members],
        avoiding=sorted(avoiding),
    )


@router.post("")
async def start(user: CurrentUser, session: SessionDep) -> GroupOut:
    return await _view(session, user, await service.start(session, user))


@router.get("/mine")
async def mine(user: CurrentUser, session: SessionDep) -> GroupOut | None:
    group = await service.mine(session, user.id)
    return await _view(session, user, group) if group else None


@router.delete("/mine", status_code=status.HTTP_204_NO_CONTENT)
async def close(user: CurrentUser, session: SessionDep) -> None:
    await service.close(session, user.id)


@router.delete("/mine/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove(member_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> None:
    await service.remove(session, user.id, member_id)


@router.post("/mine/plan")
async def choose(user: CurrentUser, session: SessionDep) -> PlanOut:
    chosen = await service.choose(session, user)
    return PlanOut.model_validate(chosen, from_attributes=True)


@router.get("/join/{code}")
async def invite(code: Code, session: SessionDep) -> InviteOut:
    group = await service.by_code(session, code)
    host = await session.get_one(User, group.host_id)
    real = "" if host.is_eval else (host.display_name or "")
    name = real.split()[0] if real.strip() else "A friend"
    return InviteOut(host=name, names=[m.name for m in group.members])


@router.post("/join/{code}")
async def join(code: Code, body: JoinIn, session: SessionDep) -> JoinedOut:
    resolved = resolve_user_allergens(body.allergens)
    if resolved.unknown:
        raise ApiError(
            422,
            "UNKNOWN_ALLERGEN",
            f"Unrecognized allergen(s): {', '.join(resolved.unknown)}.",
            hint="Use common allergen names such as peanut, dairy or egg.",
        )
    member = await service.join(session, code, body.name, body.diet, sorted(resolved.codes))
    return JoinedOut(member_id=member.id)


@router.get("/join/{code}/share/{member_id}")
async def my_share(code: Code, member_id: uuid.UUID, session: SessionDep) -> MyShareOut:
    found = await service.own_share(session, code, member_id)
    if found is None:
        return MyShareOut()
    share, view = found
    return MyShareOut(
        restaurant=view.restaurant.name if view.restaurant else None,
        dish=next((i.name for i in view.items if i.dish_id == share.dish_id), None),
        total_paise=share.total_paise,
    )
