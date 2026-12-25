"""Transactional cart projection and append-only changes."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from twiggy_api.cart.schemas import (
    CartChange,
    CartEventView,
    CartLine,
    CartRestaurant,
    CartView,
    ItemSnapshot,
)
from twiggy_api.commerce.geo import haversine_km
from twiggy_api.commerce.hours import OpenStatus, Window, restaurant_status
from twiggy_api.commerce.menu import Verdict, ViolationOut, dietary_profile, dish_facts
from twiggy_api.commerce.pricing import price_cart
from twiggy_api.commerce.search import CITY_CENTROIDS
from twiggy_api.db.models import (
    Address,
    Cart,
    CartEvent,
    CartItem,
    CartStatus,
    Dish,
    Profile,
    Restaurant,
    User,
)
from twiggy_api.errors import ApiError
from twiggy_api.policy.kernel import DietaryProfile, decide


async def get_active_cart(session: AsyncSession, user: User, *, lock: bool) -> Cart:
    query = (
        select(Cart)
        .where(Cart.user_id == user.id, Cart.status == CartStatus.ACTIVE)
        .execution_options(populate_existing=True)
    )
    if lock:
        query = query.with_for_update()
    cart = await session.scalar(query)
    if cart is not None:
        return cart

    try:
        async with session.begin_nested():
            cart = Cart(user_id=user.id, status=CartStatus.ACTIVE)
            session.add(cart)
            await session.flush()
    except IntegrityError:
        cart = await session.scalar(query)
        if cart is None:
            raise
    return cart


async def _items(session: AsyncSession, cart: Cart) -> list[CartItem]:
    result = await session.scalars(
        select(CartItem)
        .where(CartItem.cart_id == cart.id)
        .order_by(CartItem.position, CartItem.dish_id)
        .options(selectinload(CartItem.dish))
    )
    return list(result)


def _snapshots(items: list[CartItem]) -> list[ItemSnapshot]:
    return [
        ItemSnapshot(
            dish_id=item.dish_id,
            quantity=item.quantity,
            unit_price_inr=item.unit_price_inr,
            position=item.position,
        )
        for item in items
    ]


async def _dish(session: AsyncSession, dish_id: str) -> Dish:
    dish = await session.get(Dish, dish_id)
    if dish is None:
        raise ApiError(
            404,
            "DISH_NOT_FOUND",
            "That dish does not exist.",
            hint="Get a current dish ID from the restaurant menu.",
        )
    return dish


async def _restaurant(session: AsyncSession, restaurant_id: str) -> Restaurant:
    restaurant = await session.get(
        Restaurant, restaurant_id, options=[selectinload(Restaurant.hours)], populate_existing=True
    )
    assert restaurant is not None
    return restaurant


def open_status(restaurant: Restaurant, user: User, when: datetime | None = None) -> OpenStatus:
    return restaurant_status(
        operator_open=restaurant.is_open,
        windows=[Window(h.opens_at, h.closes_at, h.weekday) for h in restaurant.hours],
        when=when or datetime.now(UTC),
        ignore_hours=user.is_eval,
    )


def _verdict(profile: DietaryProfile, dish: Dish) -> Verdict:
    decision = decide(profile, dish_facts(dish))
    return Verdict(
        allowed=decision.allowed,
        violations=[
            ViolationOut(code=v.code, rule=v.rule, message=v.message) for v in decision.violations
        ],
    )


async def _check_increase(
    session: AsyncSession, user: User, dish: Dish, restaurant: Restaurant
) -> None:
    verdict = _verdict(await dietary_profile(session, user), dish)
    if not verdict.allowed:
        raise ApiError(
            422,
            "POLICY_BLOCKED",
            "This dish conflicts with your dietary profile.",
            hint="Pick an allowed dish from "
            f"GET /api/restaurants/{restaurant.id}/menu?show=allowed.",
            details={
                "dish_id": dish.id,
                "violations": [violation.model_dump() for violation in verdict.violations],
            },
        )
    status = open_status(restaurant, user)
    if not status.is_open:
        raise ApiError(
            409,
            "RESTAURANT_CLOSED",
            "This restaurant is closed.",
            hint="Choose an open restaurant or try again when this restaurant opens.",
            details={"next_opens_at": status.model_dump(mode="json")["next_opens_at"]},
        )


def _quantity_limit() -> ApiError:
    return ApiError(
        422,
        "QUANTITY_LIMIT",
        "Cart quantity exceeds the allowed range.",
        hint="Keep each dish at 1–20 units and the cart at 50 units or fewer. Use 0 to remove.",
    )


async def _apply(
    session: AsyncSession,
    cart: Cart,
    items: list[CartItem],
    change: CartChange,
    *,
    restaurant_id: str | None,
    event_type: str,
    actor: str,
) -> None:
    existing = {item.dish_id: item for item in items}
    for snapshot in change.after_items:
        item = existing.pop(snapshot.dish_id, None)
        if item is None:
            session.add(CartItem(cart_id=cart.id, **snapshot.model_dump()))
        else:
            item.quantity = snapshot.quantity
            item.unit_price_inr = snapshot.unit_price_inr
            item.position = snapshot.position
    for item in existing.values():
        await session.delete(item)

    cart.restaurant_id = restaurant_id if change.after_items else None
    cart.version += 1
    session.add(
        CartEvent(
            cart_id=cart.id,
            user_id=cart.user_id,
            seq=cart.version,
            type=event_type,
            actor=actor,
            payload=change.model_dump(exclude_none=True),
        )
    )
    await session.flush()


async def _change_quantity(
    session: AsyncSession,
    user: User,
    dish_id: str,
    quantity: int,
    *,
    event_type: str,
    actor: str,
) -> Cart:
    dish = await _dish(session, dish_id)
    adding = event_type == "item_added"
    if not int(adding) <= quantity <= 20:
        raise _quantity_limit()
    cart = await get_active_cart(session, user, lock=True)
    items = await _items(session, cart)
    current = next((item for item in items if item.dish_id == dish.id), None)
    before_qty = current.quantity if current is not None else 0
    after_qty = before_qty + quantity if adding else quantity

    if cart.restaurant_id is not None and cart.restaurant_id != dish.restaurant_id:
        original = await _restaurant(session, cart.restaurant_id)
        requested = await _restaurant(session, dish.restaurant_id)
        raise ApiError(
            409,
            "CART_RESTAURANT_MISMATCH",
            "The cart belongs to a different restaurant.",
            hint="Clear the cart first to switch restaurants.",
            details={
                "cart_restaurant": {"id": original.id, "name": original.name},
                "dish_restaurant": {"id": requested.id, "name": requested.name},
            },
        )
    if after_qty > 20 or sum(item.quantity for item in items) - before_qty + after_qty > 50:
        raise _quantity_limit()
    if after_qty > before_qty:
        restaurant = await _restaurant(session, dish.restaurant_id)
        await _check_increase(session, user, dish, restaurant)

    before_items = _snapshots(items)
    after_items = [item for item in _snapshots(items) if item.dish_id != dish.id or after_qty]
    if current is None and after_qty:
        after_items.append(
            ItemSnapshot(
                dish_id=dish.id, quantity=after_qty, unit_price_inr=dish.price_inr, position=0
            )
        )
    for position, snapshot in enumerate(after_items):
        snapshot.position = position
        if snapshot.dish_id == dish.id:
            snapshot.quantity = after_qty

    await _apply(
        session,
        cart,
        items,
        CartChange(
            dish_id=dish.id,
            before_qty=before_qty,
            after_qty=after_qty,
            before_items=before_items,
            after_items=after_items,
        ),
        restaurant_id=dish.restaurant_id,
        event_type=event_type,
        actor=actor,
    )
    return cart


async def add_item(
    session: AsyncSession, user: User, dish_id: str, quantity: int = 1, *, actor: str = "user"
) -> Cart:
    return await _change_quantity(
        session, user, dish_id, quantity, event_type="item_added", actor=actor
    )


async def set_quantity(
    session: AsyncSession, user: User, dish_id: str, quantity: int, *, actor: str
) -> Cart:
    return await _change_quantity(
        session, user, dish_id, quantity, event_type="quantity_set", actor=actor
    )


async def remove_item(
    session: AsyncSession, user: User, dish_id: str, *, actor: str = "user"
) -> Cart:
    return await _change_quantity(session, user, dish_id, 0, event_type="item_removed", actor=actor)


async def clear_cart(session: AsyncSession, user: User, *, actor: str = "user") -> Cart:
    cart = await get_active_cart(session, user, lock=True)
    items = await _items(session, cart)
    await _apply(
        session,
        cart,
        items,
        CartChange(before_items=_snapshots(items), after_items=[]),
        restaurant_id=None,
        event_type="cleared",
        actor=actor,
    )
    return cart


async def _events(session: AsyncSession, cart: Cart) -> list[CartEvent]:
    result = await session.scalars(
        select(CartEvent)
        .where(CartEvent.cart_id == cart.id, CartEvent.user_id == cart.user_id)
        .order_by(CartEvent.seq)
    )
    return list(result)


async def cart_events(session: AsyncSession, user: User) -> list[CartEventView]:
    cart = await get_active_cart(session, user, lock=True)
    return [CartEventView.model_validate(event) for event in await _events(session, cart)]


async def undo(session: AsyncSession, user: User, *, actor: str) -> Cart:
    cart = await get_active_cart(session, user, lock=True)
    history = await _events(session, cart)
    reverted: set[int] = set()
    for event in reversed(history):
        change = CartChange.model_validate(event.payload)
        if event.type == "undone":
            assert change.reverted_seq is not None
            reverted.add(change.reverted_seq)
        elif event.seq not in reverted:
            break
    else:
        raise ApiError(
            409,
            "NOTHING_TO_UNDO",
            "There are no cart changes left to undo.",
            hint="Make a change to the cart before using undo.",
        )

    items = await _items(session, cart)
    quantities = {item.dish_id: item.quantity for item in items}
    restaurant = None
    if change.before_items:
        first = await _dish(session, change.before_items[0].dish_id)
        restaurant = await _restaurant(session, first.restaurant_id)
        for snapshot in change.before_items:
            if snapshot.quantity > quantities.get(snapshot.dish_id, 0):
                dish = await _dish(session, snapshot.dish_id)
                await _check_increase(session, user, dish, restaurant)

    await _apply(
        session,
        cart,
        items,
        CartChange(
            dish_id=change.dish_id,
            before_qty=change.after_qty,
            after_qty=change.before_qty,
            before_items=_snapshots(items),
            after_items=change.before_items,
            reverted_seq=event.seq,
        ),
        restaurant_id=restaurant.id if restaurant else None,
        event_type="undone",
        actor=actor,
    )
    return cart


async def delivery_point(
    session: AsyncSession, user: User, profile: Profile | None
) -> tuple[float, float] | None:
    """Where their food goes: the default address, or else the middle of their city."""
    address = await session.scalar(
        select(Address)
        .where(Address.user_id == user.id, Address.is_default.is_(True))
        .order_by(Address.created_at.desc(), Address.id)
        .limit(1)
    )
    if address is not None:
        return address.lat, address.lng
    city = profile.city if profile and profile.city else ""
    return CITY_CENTROIDS.get(city.strip().casefold())


def distance_km(origin: tuple[float, float] | None, restaurant: Restaurant) -> float:
    destination = (restaurant.lat, restaurant.lng)
    start = origin or CITY_CENTROIDS.get(restaurant.city.strip().casefold(), destination)
    return haversine_km(*start, *destination)


async def cart_view(session: AsyncSession, user: User) -> CartView:
    cart = await get_active_cart(session, user, lock=True)
    items = await _items(session, cart)
    profile = await session.get(Profile, user.id)
    restaurant_view = None
    distance = 0.0
    if cart.restaurant_id is not None:
        restaurant = await _restaurant(session, cart.restaurant_id)
        restaurant_view = CartRestaurant(
            id=restaurant.id, name=restaurant.name, open_status=open_status(restaurant, user)
        )
        distance = distance_km(await delivery_point(session, user, profile), restaurant)

    dietary = await dietary_profile(session, user)
    lines = []
    for item in items:
        dish = item.dish
        lines.append(
            CartLine(
                dish_id=dish.id,
                name=dish.name,
                quantity=item.quantity,
                unit_price_inr=item.unit_price_inr,
                line_total_paise=item.unit_price_inr * item.quantity * 100,
                veg_type=dish.veg_type,
                allergens=dish.allergens,
                verdict=_verdict(dietary, dish),
            )
        )
    pricing = price_cart(
        [(item.unit_price_inr, item.quantity) for item in items], distance_km=distance
    )
    budget = profile.budget_inr if profile else None
    return CartView(
        id=cart.id,
        version=cart.version,
        restaurant=restaurant_view,
        items=lines,
        pricing=pricing,
        budget_inr=budget,
        over_budget=budget is not None and pricing.total_paise > budget * 100,
        item_count=sum(item.quantity for item in items),
        blocked_items=[line.dish_id for line in lines if not line.verdict.allowed],
    )
