from datetime import UTC, datetime

from sqlalchemy import column, func, select, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy_api.db.models import Dish, Order, OrderStatus, Restaurant, User
from twiggy_api.memory.profile import OrderLine, TasteProfile, build_profile
from twiggy_api.orders.schemas import OrderItemOut


async def load_profile(session: AsyncSession, user: User) -> TasteProfile:
    recent_orders = (
        select(Order.id, Order.restaurant_id, Order.created_at, Order.items)
        .where(Order.user_id == user.id, Order.status != OrderStatus.CANCELLED)
        .order_by(Order.created_at.desc(), Order.id.desc())
        .limit(50)
        .subquery()
    )
    snapshots = func.jsonb_array_elements(recent_orders.c["items"])
    items = snapshots.table_valued(column("value", JSONB))
    item = items.c.value
    result = await session.execute(
        select(recent_orders.c.id, recent_orders.c.created_at, item, Restaurant, Dish)
        .select_from(recent_orders)
        .join(Restaurant, Restaurant.id == recent_orders.c.restaurant_id)
        .join(items, true())
        .outerjoin(
            Dish,
            (Dish.id == item["dish_id"].astext) & (Dish.restaurant_id == Restaurant.id),
        )
    )
    rows = []
    for order_id, ordered_at, snapshot, restaurant, dish in result.tuples():
        line = OrderItemOut.model_validate(snapshot)
        rows.append(
            OrderLine(
                order_id=order_id,
                dish_id=line.dish_id,
                name=dish.name if dish is not None else line.name,
                restaurant_id=restaurant.id,
                restaurant_name=restaurant.name,
                cuisine=restaurant.cuisine,
                spice_level=dish.spice_level if dish is not None else None,
                quantity=line.quantity,
                ordered_at=ordered_at,
            )
        )
    return build_profile(rows, now=datetime.now(UTC))
