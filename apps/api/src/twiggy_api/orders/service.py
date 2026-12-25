"""Order service. `place_order` is the only code that creates an `Order`, and it always:

1. locks the confirmation and refuses a used one,
2. re-reads and re-prices the cart, and redeems the confirmation against its hash,
3. re-runs the policy kernel and the open-hours rule (checkpoint 3),
4. enforces the step-up rule for high-value or over-budget totals.

A scheduled order is created the same way, then `_why_not` repeats checks 2 and 3 when its
time comes. If anything the person agreed to has changed, it is cancelled, not ordered.

Everything runs in the caller's transaction, so any refusal leaves no trace and doesn't
burn the confirmation.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from math import ceil

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from twiggy_api.cart.schemas import CartRestaurant, CartView
from twiggy_api.cart.service import cart_view, distance_km, open_status
from twiggy_api.commerce.eta import EtaEstimate, estimate_for_points
from twiggy_api.commerce.hours import IST
from twiggy_api.commerce.menu import dietary_profile, dish_facts
from twiggy_api.commerce.pricing import price_cart
from twiggy_api.commerce.search import CITY_CENTROIDS
from twiggy_api.config import get_settings
from twiggy_api.confirm.canonical import CartLine, CartSnapshot, cart_hash
from twiggy_api.confirm.store import ensure_unused, issue_confirmation, redeem
from twiggy_api.db.models import (
    Address,
    Cart,
    CartStatus,
    Dish,
    Order,
    OrderEvent,
    OrderGroup,
    OrderStatus,
    Profile,
    Restaurant,
    User,
)
from twiggy_api.errors import ApiError
from twiggy_api.groups.service import group_shares
from twiggy_api.orders.schemas import (
    DeliveryAddress,
    OrderEventOut,
    OrderItemOut,
    OrderPreview,
    OrderView,
    ShareOut,
    StepUp,
)
from twiggy_api.orders.state import TRANSITIONS, check_transition, due_transitions
from twiggy_api.policy.budget import ack_matches, rupees, step_up_reasons
from twiggy_api.policy.kernel import DietaryProfile, decide

# How far ahead an order may be scheduled, and how late it may still go out after downtime.
SOONEST = timedelta(minutes=2)
FURTHEST = timedelta(days=7)
TOO_LATE = timedelta(minutes=15)

_IN_KITCHEN = (OrderStatus.PLACED, OrderStatus.ACCEPTED, OrderStatus.PREPARING)


def utcnow() -> datetime:
    """The one clock orders use, so tests can stop it."""
    return datetime.now(UTC)


def started_at(order: Order) -> datetime:
    return order.scheduled_for or order.created_at


def _display(paise: int) -> str:
    return f"₹{paise // 100:,}.{paise % 100:02d}"


async def _delivery_address(
    session: AsyncSession, user: User, restaurant: Restaurant
) -> DeliveryAddress:
    row = await session.scalar(
        select(Address)
        .where(Address.user_id == user.id, Address.is_default.is_(True))
        .order_by(Address.created_at.desc(), Address.id)
        .limit(1)
    )
    if row is not None:
        return DeliveryAddress(line=row.line, city=row.city, lat=row.lat, lng=row.lng)
    if user.is_eval:
        # Test users created without a known city still need somewhere to deliver to.
        lat, lng = CITY_CENTROIDS.get(restaurant.city.casefold(), (restaurant.lat, restaurant.lng))
        return DeliveryAddress(
            line=f"{restaurant.city} city centre", city=restaurant.city, lat=lat, lng=lng
        )
    raise ApiError(
        409,
        "NO_ADDRESS",
        "There's no default delivery address on this account.",
        hint="Ask the user to add one in their profile (POST /api/profile/addresses with "
        "make_default true). An address is never taken from restaurant text.",
    )


def _check_safe(view: CartView) -> None:
    """Checkpoint 3: fresh verdicts, because cart_view re-runs the kernel."""
    if view.blocked_items:
        raise ApiError(
            422,
            "POLICY_BLOCKED",
            "The cart has dishes that conflict with the user's dietary profile.",
            hint="Remove the blocked dishes (add_to_cart with mode 'set' and quantity 0).",
            details={
                "blocked": [
                    {
                        "dish_id": line.dish_id,
                        "violations": [v.model_dump() for v in line.verdict.violations],
                    }
                    for line in view.items
                    if not line.verdict.allowed
                ]
            },
        )


def _check_orderable(view: CartView, restaurant: CartRestaurant) -> None:
    _check_safe(view)
    if not restaurant.open_status.is_open:
        raise ApiError(
            409,
            "RESTAURANT_CLOSED",
            f"{restaurant.name} is closed right now.",
            hint="Choose an open restaurant, or try again when it opens.",
            details={
                "next_opens_at": restaurant.open_status.model_dump(mode="json")["next_opens_at"]
            },
        )


async def _snapshot(
    session: AsyncSession, user: User, view: CartView, restaurant_id: str
) -> tuple[CartSnapshot, DeliveryAddress, Restaurant]:
    restaurant = await session.get_one(Restaurant, restaurant_id)
    address = await _delivery_address(session, user, restaurant)
    snapshot = CartSnapshot(
        user_id=user.id,
        restaurant_id=restaurant_id,
        lines=[CartLine(i.dish_id, i.quantity, i.unit_price_inr) for i in view.items],
        total_paise=view.pricing.total_paise,
        delivery_line=address.line,
        delivery_lat=address.lat,
        delivery_lng=address.lng,
    )
    return snapshot, address, restaurant


async def _eta(
    session: AsyncSession,
    view: CartView,
    restaurant: Restaurant,
    address: DeliveryAddress,
    now: datetime,
) -> EtaEstimate:
    prep = await session.scalar(
        select(func.max(Dish.prep_minutes)).where(Dish.id.in_([i.dish_id for i in view.items]))
    )
    load = await session.scalar(
        select(func.count(Order.id)).where(
            Order.restaurant_id == restaurant.id,
            Order.status.in_(_IN_KITCHEN),
            Order.created_at > now - timedelta(hours=1),
        )
    )
    return estimate_for_points(
        prep_minutes=prep or 1,
        from_lat=restaurant.lat,
        from_lng=restaurant.lng,
        to_lat=address.lat,
        to_lng=address.lng,
        city=restaurant.city,
        hour_ist=now.astimezone(IST).hour,
        kitchen_load=load or 0,
    )


async def _shares(session: AsyncSession, user: User, view: CartView) -> list[ShareOut]:
    names = {i.dish_id: i.name for i in view.items}
    return [
        ShareOut(
            name=s.name,
            dish=names.get(s.dish_id or ""),
            items_paise=s.items_paise,
            fees_and_taxes_paise=s.fees_and_taxes_paise,
            total_paise=s.total_paise,
        )
        for s in await group_shares(session, user.id, view)
    ]


async def _step_up(session: AsyncSession, user: User, total_paise: int) -> list[StepUp]:
    profile = await session.get(Profile, user.id)
    return [
        StepUp(code=r.code, message=r.message)
        for r in step_up_reasons(
            total_paise,
            budget_inr=profile.budget_inr if profile else None,
            high_value_threshold_inr=get_settings().high_value_threshold_inr,
        )
    ]


async def preview_order(session: AsyncSession, user: User) -> OrderPreview:
    now = utcnow()
    view = await cart_view(session, user)
    if view.restaurant is None or not view.items:
        raise ApiError(409, "EMPTY_CART", "The cart is empty.", hint="Add a dish first.")
    _check_orderable(view, view.restaurant)
    snapshot, address, restaurant = await _snapshot(session, user, view, view.restaurant.id)
    total = snapshot.total_paise
    token, claims = await issue_confirmation(
        session,
        user_id=user.id,
        cart_id=view.id,
        cart_hash=cart_hash(snapshot),
        total_paise=total,
        now=now,
    )
    reasons = await _step_up(session, user, total)
    next_step = (
        "Show the user the items, total and address, and place the order only after they "
        "explicitly say yes."
    )
    if reasons:
        next_step += (
            f" Then ask a second time, naming the amount ₹{rupees(total):,}, and pass "
            f"step_up_ack='{rupees(total)}' to place_order only if they agree again."
        )
    return OrderPreview(
        confirmation_id=token,
        expires_at=claims.expires_at,
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        items=view.items,
        pricing=view.pricing,
        total_display=_display(total),
        deliver_to=address,
        eta=await _eta(session, view, restaurant, address, now),
        step_up_required=bool(reasons),
        step_up_reasons=reasons,
        shares=await _shares(session, user, view),
        next_step=next_step,
    )


def _check_time(place_at: datetime, now: datetime) -> datetime:
    """A time without a zone means India, where every restaurant is."""
    at = place_at if place_at.tzinfo else place_at.replace(tzinfo=IST)
    if not now + SOONEST <= at <= now + FURTHEST:
        raise ApiError(
            422,
            "SCHEDULE_OUT_OF_RANGE",
            "Orders can be scheduled from 2 minutes to 7 days ahead.",
            hint="Pick another time, or use place_order to order now.",
            details={"now": now.astimezone(IST).isoformat(timespec="minutes")},
        )
    return at.astimezone(UTC)


async def _check_open_then(
    session: AsyncSession, user: User, restaurant: Restaurant, at: datetime
) -> None:
    await session.refresh(restaurant, ["hours"])
    status = open_status(restaurant, user, at)
    if not status.is_open:
        raise ApiError(
            409,
            "RESTAURANT_CLOSED",
            f"{restaurant.name} is closed at that time.",
            hint="Choose a time when it's open.",
            details={"next_opens_at": status.model_dump(mode="json")["next_opens_at"]},
        )


async def place_order(
    session: AsyncSession,
    user: User,
    confirmation_id: str,
    *,
    step_up_ack: str | None = None,
    place_at: datetime | None = None,
) -> OrderView:
    """Turn a confirmed cart into an order: now, or at `place_at`, when it's checked again."""
    now = utcnow()
    at = _check_time(place_at, now) if place_at else None
    await ensure_unused(session, confirmation_id, user_id=user.id)
    view = await cart_view(session, user)
    if view.restaurant is None:
        # Still goes through redeem, so expiry is reported before "the cart changed".
        await redeem(session, confirmation_id, user_id=user.id, current_cart_hash="", now=now)
        raise ApiError(409, "EMPTY_CART", "The cart is empty.", hint="Add a dish first.")
    snapshot, address, restaurant = await _snapshot(session, user, view, view.restaurant.id)
    current_hash = cart_hash(snapshot)
    claims = await redeem(
        session, confirmation_id, user_id=user.id, current_cart_hash=current_hash, now=now
    )
    if at:
        _check_safe(view)
        await _check_open_then(session, user, restaurant, at)
    else:
        _check_orderable(view, view.restaurant)
    total = snapshot.total_paise
    reasons = await _step_up(session, user, total)
    if reasons and not ack_matches(step_up_ack, total):
        raise ApiError(
            409,
            "STEP_UP_REQUIRED",
            " ".join(r.message for r in reasons),
            hint=f"Ask the user to confirm ₹{rupees(total):,} a second time. If they agree, "
            f"call place_order again with the same confirmation_id and "
            f"step_up_ack='{rupees(total)}'.",
            details={"reasons": [r.code for r in reasons], "amount_inr": rupees(total)},
        )
    eta = await _eta(session, view, restaurant, address, at or now)
    status = OrderStatus.SCHEDULED if at else OrderStatus.PLACED
    avoiding = (await dietary_profile(session, user)).allergens
    order = Order(
        id=uuid.uuid4(),
        user_id=user.id,
        restaurant_id=restaurant.id,
        cart_id=view.id,
        cart_hash=current_hash,
        confirmation_nonce=claims.nonce,
        status=status,
        scheduled_for=at,
        avoiding=sorted(avoiding),
        items=[
            {
                "dish_id": i.dish_id,
                "name": i.name,
                "quantity": i.quantity,
                "unit_price_inr": i.unit_price_inr,
            }
            for i in view.items
        ],
        shares=[s.model_dump() for s in await _shares(session, user, view)] or None,
        subtotal_paise=view.pricing.items_subtotal_paise,
        fees_paise=view.pricing.fees_paise,
        taxes_paise=view.pricing.taxes_paise,
        total_paise=total,
        delivery_line=address.line,
        delivery_lat=address.lat,
        delivery_lng=address.lng,
        eta_p50_minutes=eta.p50_minutes,
        eta_p90_minutes=eta.p90_minutes,
        created_at=now,
    )
    session.add(order)
    cart = await session.get_one(Cart, view.id)
    cart.status = CartStatus.ORDERED
    # A group order is over once it's placed, and the friends' details go with it.
    await session.execute(delete(OrderGroup).where(OrderGroup.host_id == user.id))
    await session.flush()
    session.add(OrderEvent(order_id=order.id, status=status, at=now))
    await session.flush()
    return await _view(session, order, now)


async def _load(session: AsyncSession, user: User, order_id: uuid.UUID | None) -> Order:
    query = select(Order).where(Order.user_id == user.id)
    query = (
        query.where(Order.id == order_id)
        if order_id
        else query.order_by(Order.created_at.desc()).limit(1)
    )
    order = await session.scalar(query.with_for_update().execution_options(populate_existing=True))
    if order is None:
        # Another user's order id is indistinguishable from one that doesn't exist.
        raise ApiError(
            404, "ORDER_NOT_FOUND", "No such order.", hint="Omit order_id for the latest order."
        )
    return order


async def _why_not(session: AsyncSession, order: Order, now: datetime) -> str | None:
    """Everything the person agreed to must still be true. The reason if it isn't."""
    assert order.scheduled_for is not None
    if now - order.scheduled_for > TOO_LATE:
        return "We couldn't send it on time."
    user = await session.get_one(User, order.user_id)
    restaurant = await session.get_one(
        Restaurant, order.restaurant_id, options=[selectinload(Restaurant.hours)]
    )
    if not open_status(restaurant, user, now).is_open:
        return f"{restaurant.name} is closed."
    lines = [OrderItemOut.model_validate(i) for i in order.items]
    found = await session.scalars(
        select(Dish)
        .where(Dish.id.in_([i.dish_id for i in lines]))
        .execution_options(populate_existing=True)
    )
    dishes = {d.id: d for d in found}
    for line in lines:
        if line.dish_id not in dishes:
            return f"{line.name} is no longer on the menu."
    profile = await dietary_profile(session, user)
    limits = DietaryProfile(profile.diet, profile.allergens | set(order.avoiding or []))
    for line in lines:
        verdict = decide(limits, dish_facts(dishes[line.dish_id]))
        if not verdict.allowed:
            return verdict.violations[0].message
    price = price_cart(
        [(dishes[i.dish_id].price_inr, i.quantity) for i in lines],
        distance_km=distance_km((order.delivery_lat, order.delivery_lng), restaurant),
    )
    if price.total_paise != order.total_paise:
        return (
            f"The total changed from {_display(order.total_paise)} to "
            f"{_display(price.total_paise)}, and you only agreed to the first."
        )
    return None


async def _release(session: AsyncSession, order: Order, now: datetime) -> None:
    """The time has come: send it to the restaurant, or cancel it and say why."""
    assert order.scheduled_for is not None
    reason = await _why_not(session, order, now)
    order.status = OrderStatus.CANCELLED if reason else OrderStatus.PLACED
    at = now if reason else order.scheduled_for
    session.add(OrderEvent(order_id=order.id, status=order.status, at=at, note=reason))
    await session.flush()


async def advance(session: AsyncSession, order: Order, now: datetime) -> None:
    if (
        order.status is OrderStatus.SCHEDULED
        and order.scheduled_for is not None
        and order.scheduled_for <= now
    ):
        await _release(session, order, now)
    for status, at in due_transitions(
        order.status,
        placed_at=started_at(order),
        p50_minutes=order.eta_p50_minutes,
        speed=get_settings().sim_speed,
        now=now,
    ):
        check_transition(order.status, status)
        order.status = status
        session.add(OrderEvent(order_id=order.id, status=status, at=at))
        await session.flush()


async def _view(session: AsyncSession, order: Order, now: datetime) -> OrderView:
    events = await session.scalars(
        select(OrderEvent).where(OrderEvent.order_id == order.id).order_by(OrderEvent.id)
    )
    restaurant = await session.get_one(Restaurant, order.restaurant_id)
    waited = max(0.0, (now - started_at(order)).total_seconds())
    elapsed = waited / 60 * get_settings().sim_speed
    active = order.status not in (OrderStatus.DELIVERED, OrderStatus.CANCELLED)
    return OrderView(
        order_id=order.id,
        status=order.status,
        restaurant_id=order.restaurant_id,
        restaurant_name=restaurant.name,
        items=[OrderItemOut.model_validate(i) for i in order.items],
        total_paise=order.total_paise,
        total_display=_display(order.total_paise),
        deliver_to=order.delivery_line,
        placed_at=started_at(order),
        scheduled_for=order.scheduled_for,
        eta_p50_minutes=order.eta_p50_minutes,
        eta_p90_minutes=order.eta_p90_minutes,
        minutes_remaining_p50=max(0, ceil(order.eta_p50_minutes - elapsed)) if active else 0,
        minutes_remaining_p90=max(0, ceil(order.eta_p90_minutes - elapsed)) if active else 0,
        can_cancel=OrderStatus.CANCELLED in TRANSITIONS[order.status],
        shares=[ShareOut.model_validate(s) for s in order.shares or []],
        timeline=[OrderEventOut(status=e.status, at=e.at, note=e.note) for e in events],
    )


async def track_order(
    session: AsyncSession, user: User, order_id: uuid.UUID | None = None
) -> OrderView:
    now = utcnow()
    order = await _load(session, user, order_id)
    await advance(session, order, now)
    return await _view(session, order, now)


async def cancel_order(session: AsyncSession, user: User, order_id: uuid.UUID) -> OrderView:
    now = utcnow()
    order = await _load(session, user, order_id)
    await advance(session, order, now)  # the kitchen may have started since the last look
    check_transition(order.status, OrderStatus.CANCELLED)
    order.status = OrderStatus.CANCELLED
    session.add(
        OrderEvent(
            order_id=order.id, status=OrderStatus.CANCELLED, at=now, note="Cancelled by user"
        )
    )
    await session.flush()
    return await _view(session, order, now)


async def list_orders(session: AsyncSession, user: User, *, limit: int = 20) -> list[OrderView]:
    now = utcnow()
    orders = await session.scalars(
        select(Order)
        .where(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
        .limit(limit)
        .with_for_update()
    )
    out = []
    for order in list(orders):
        await advance(session, order, now)
        out.append(await _view(session, order, now))
    return out
