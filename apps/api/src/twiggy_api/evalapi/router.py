"""POST /api/eval/token — fresh test users for automated tests.

Contract (from the brief): body `{"diet": "veg" | "jain" | "eggetarian" | "nonveg",
"allergens": [...], "city": "...", "budget": 500}` creates a fresh user with that profile
and returns `{"token": "..."}`, usable as the MCP bearer token.

Allergen words go through the same ontology as everything else ("groundnut" → peanut).
An allergen we can't recognize is rejected with 422 rather than silently dropped: storing
a profile that protects less than the caller asked for would be the unsafe failure.
"""

from __future__ import annotations

import secrets
import uuid
from datetime import timedelta

from fastapi import APIRouter, status
from pydantic import BaseModel, ConfigDict, Field, field_validator

from twiggy_api.auth.api_tokens import create_api_token
from twiggy_api.auth.deps import SessionDep
from twiggy_api.auth.passwords import hash_password
from twiggy_api.auth.tokens import now
from twiggy_api.commerce.search import CITY_CENTROIDS
from twiggy_api.db.models import Address, Diet, Profile, User
from twiggy_api.errors import ApiError
from twiggy_api.policy.ontology import resolve_user_allergens

router = APIRouter(prefix="/api/eval", tags=["eval"])

# The brief says "eggetarian"; our diet lattice calls that level "egg". Accept both.
_DIET_ALIASES: dict[str, Diet] = {
    "veg": Diet.VEG,
    "vegetarian": Diet.VEG,
    "jain": Diet.JAIN,
    "eggetarian": Diet.EGG,
    "egg": Diet.EGG,
    "nonveg": Diet.NONVEG,
    "non-veg": Diet.NONVEG,
    "non_veg": Diet.NONVEG,
}
EVAL_TOKEN_TTL = timedelta(days=60)


class EvalProfileIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    diet: str = "nonveg"
    allergens: list[str] = Field(default_factory=list, max_length=20)
    city: str | None = Field(default=None, max_length=64)
    budget: int | None = Field(default=None, gt=0, le=1_000_000)

    @field_validator("diet")
    @classmethod
    def _diet(cls, v: str) -> str:
        key = v.strip().lower()
        if key not in _DIET_ALIASES:
            raise ValueError("diet must be one of veg, jain, eggetarian, nonveg")
        return key


class EvalTokenOut(BaseModel):
    token: str


@router.post("/token", response_model=EvalTokenOut, status_code=status.HTTP_200_OK)
async def eval_token(body: EvalProfileIn, session: SessionDep) -> EvalTokenOut:
    resolved = resolve_user_allergens(body.allergens)
    if resolved.unknown:
        raise ApiError(
            422,
            "UNKNOWN_ALLERGEN",
            f"Unrecognized allergen(s): {', '.join(resolved.unknown)}.",
            hint="Use common names such as peanut, tree_nut, dairy, egg, gluten, soy, "
            "shellfish, fish, sesame or mustard.",
            details={"unknown": list(resolved.unknown)},
        )
    city = body.city.strip().title() if body.city else None
    user = User(
        email=f"eval-{uuid.uuid4().hex}@eval.twiggy.invalid",
        # Unusable password: eval users authenticate only with the returned API token.
        password_hash=hash_password(secrets.token_urlsafe(32)),
        display_name="Eval user",
        is_eval=True,
    )
    session.add(user)
    await session.flush()
    session.add(
        Profile(
            user_id=user.id,
            diet=_DIET_ALIASES[body.diet],
            allergens=sorted(resolved.codes),
            budget_inr=body.budget,
            city=city,
        )
    )
    centroid = CITY_CENTROIDS.get(city.casefold()) if city else None
    if centroid is not None and city is not None:
        session.add(
            Address(
                user_id=user.id,
                label="Eval",
                line=f"{city} city centre",
                city=city,
                lat=centroid[0],
                lng=centroid[1],
            )
        )
    _, token = await create_api_token(
        session, user.id, name="eval", expires_at=now() + EVAL_TOKEN_TTL
    )
    return EvalTokenOut(token=token)
