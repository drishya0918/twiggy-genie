from fastapi import APIRouter

from twiggy_api.auth.deps import CurrentUser, SessionDep
from twiggy_api.cart import service
from twiggy_api.cart.schemas import AddItem, CartEventView, CartView, SetQuantity

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("")
async def get_cart(session: SessionDep, user: CurrentUser) -> CartView:
    return await service.cart_view(session, user)


@router.post("/items")
async def add_item(body: AddItem, session: SessionDep, user: CurrentUser) -> CartView:
    await service.add_item(session, user, body.dish_id, body.quantity)
    return await service.cart_view(session, user)


@router.patch("/items/{dish_id}")
async def set_quantity(
    dish_id: str, body: SetQuantity, session: SessionDep, user: CurrentUser
) -> CartView:
    await service.set_quantity(session, user, dish_id, body.quantity, actor="user")
    return await service.cart_view(session, user)


@router.delete("/items/{dish_id}")
async def remove_item(dish_id: str, session: SessionDep, user: CurrentUser) -> CartView:
    await service.remove_item(session, user, dish_id)
    return await service.cart_view(session, user)


@router.delete("")
async def clear_cart(session: SessionDep, user: CurrentUser) -> CartView:
    await service.clear_cart(session, user)
    return await service.cart_view(session, user)


@router.post("/undo")
async def undo(session: SessionDep, user: CurrentUser) -> CartView:
    await service.undo(session, user, actor="user")
    return await service.cart_view(session, user)


@router.get("/events")
async def get_events(session: SessionDep, user: CurrentUser) -> list[CartEventView]:
    return await service.cart_events(session, user)
