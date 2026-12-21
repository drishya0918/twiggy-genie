from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, status
from sqlalchemy import select, update

from twiggy_api.auth.deps import CurrentUser, SessionDep
from twiggy_api.db.models import Address, Diet, Profile, User
from twiggy_api.errors import ApiError
from twiggy_api.policy.ontology import resolve_user_allergens
from twiggy_api.profile.geocode import geocode
from twiggy_api.profile.schemas import AddressCreate, AddressOut, ProfileOut, ProfilePatch

router = APIRouter(prefix="/api/profile", tags=["profile"])


async def _profile_out(session: SessionDep, user_id: UUID, profile: Profile | None) -> ProfileOut:
    rows = await session.scalars(
        select(Address).where(Address.user_id == user_id).order_by(Address.created_at, Address.id)
    )
    addresses = [AddressOut.model_validate(row) for row in rows]
    return ProfileOut(
        diet=profile.diet if profile else Diet.NONVEG,
        allergens=profile.allergens if profile else [],
        budget_inr=profile.budget_inr if profile else None,
        city=profile.city if profile else None,
        addresses=addresses,
        default_address=next((address for address in addresses if address.is_default), None),
    )


async def _lock_user(session: SessionDep, user_id: UUID) -> None:
    # The user row exists even when there are no profile or address rows to lock.
    await session.execute(select(User.id).where(User.id == user_id).with_for_update())


@router.get("")
async def get_profile(user: CurrentUser, session: SessionDep) -> ProfileOut:
    return await _profile_out(session, user.id, await session.get(Profile, user.id))


@router.patch("")
async def patch_profile(body: ProfilePatch, user: CurrentUser, session: SessionDep) -> ProfileOut:
    await _lock_user(session, user.id)
    profile = await session.get(Profile, user.id)
    if profile is None:
        profile = Profile(user_id=user.id)
        session.add(profile)

    if body.diet is not None:
        profile.diet = body.diet
    if body.allergens is not None:
        resolved = resolve_user_allergens(body.allergens)
        if resolved.unknown:
            raise ApiError(
                422,
                "UNKNOWN_ALLERGEN",
                f"Unrecognized allergen(s): {', '.join(resolved.unknown)}.",
                hint="Use common allergen names such as peanut, dairy or egg.",
                details={"unknown": list(resolved.unknown)},
            )
        profile.allergens = sorted(resolved.codes)
    if "budget_inr" in body.model_fields_set:
        profile.budget_inr = body.budget_inr
    if "city" in body.model_fields_set:
        profile.city = body.city
    await session.flush()
    return await _profile_out(session, user.id, profile)


@router.post("/addresses", status_code=status.HTTP_201_CREATED)
async def create_address(body: AddressCreate, user: CurrentUser, session: SessionDep) -> AddressOut:
    lat, lng = body.lat, body.lng
    if lat is None or lng is None:
        lat, lng = geocode(body.city, body.line)

    if body.make_default:
        await _lock_user(session, user.id)
        await session.execute(
            update(Address)
            .where(Address.user_id == user.id, Address.is_default.is_(True))
            .values(is_default=False)
        )
    address = Address(
        user_id=user.id,
        label=body.label,
        line=body.line,
        city=body.city,
        lat=lat,
        lng=lng,
        is_default=body.make_default,
    )
    session.add(address)
    await session.flush()
    return AddressOut.model_validate(address)


@router.delete("/addresses/{address_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_address(address_id: UUID, user: CurrentUser, session: SessionDep) -> None:
    address = await session.scalar(
        select(Address).where(Address.id == address_id, Address.user_id == user.id)
    )
    if address is None:
        raise ApiError(404, "ADDRESS_NOT_FOUND", "No address with that ID was found.")
    await session.delete(address)
