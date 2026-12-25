"""A stand-in API for working on the web app without Postgres.

    python scripts/dev_api.py        # http://localhost:8000, then NEXT_PUBLIC_API_URL=...

The real agent, policy kernel and pricing over the in-memory shop from the agent tests, with
the same routes and shapes as the real API. Set LLM_API_KEY in .env for real replies.
Development only: anything is accepted as a password and nothing is stored.
"""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import sys
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "agent" / "tests"))

import uvicorn  # noqa: E402
from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.encoders import jsonable_encoder  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import JSONResponse, StreamingResponse  # noqa: E402

from genie.graph import Deps, run_turn  # noqa: E402
from genie.llm import OpenAICompatible, connect  # noqa: E402
from genie.quarantine import Quarantine  # noqa: E402
from genie.state import ConversationState  # noqa: E402
from twiggy_api.config import get_settings  # noqa: E402
from twiggy_api.db.models import Diet, OrderStatus, VegType  # noqa: E402
from twiggy_api.genie_api.ledger import Meter  # noqa: E402
from twiggy_api.genie_api.router import frame  # noqa: E402
from twiggy_api.groups.planner import Member, Option, Place, plan  # noqa: E402
from twiggy_api.groups.shares import Claim, split_bill  # noqa: E402
from twiggy_api.orders.state import TRANSITIONS, due_transitions  # noqa: E402
from twiggy_api.policy.kernel import DishFacts  # noqa: E402
from twiggy_api.policy.ontology import dish_allergens  # noqa: E402
from twiggy_api.suggest.router import part_of_day, pick, ranked  # noqa: E402
from twiggy_api.suggest.weather import City  # noqa: E402
from twiggy_evals.shop import Shop  # noqa: E402

SPEED = float(os.environ.get("SIM_SPEED", "20"))


class FullShop(Shop):
    """Fills in the fields the UI reads that the agent itself doesn't need."""

    def shares(self) -> list[dict[str, Any]]:
        return next((shares_of(p) for p in people.values() if p.shop is self), [])

    def close_group(self) -> None:
        for code in [code for code, (host, *_) in groups.items() if host.shop is self]:
            del groups[code]

    def view_cart(self) -> dict[str, Any]:
        cart = super().view_cart()
        for item in cart["items"]:
            d = self.dishes[item["dish_id"]]
            verdict = self._decide(d)
            item |= {
                "unit_price_inr": d["price"],
                "line_total_paise": d["price"] * item["quantity"] * 100,
                "veg_type": d["veg_type"],
                "allergens": self._dish(d)["allergens"],
                "verdict": verdict,
            }
        blocked = [i["dish_id"] for i in cart["items"] if not i["verdict"]["allowed"]]
        total = cart["pricing"]["total_paise"]
        over = self.budget is not None and total > self.budget * 100
        return cart | {"budget_inr": self.budget, "over_budget": over, "blocked_items": blocked}

    def preview_order(self) -> dict[str, Any]:
        preview = super().preview_order()
        rid = self.dishes[next(iter(self.cart))]["restaurant_id"]
        prep = max(self.dishes[d]["prep_minutes"] for d in self.cart)
        p50 = self._eta(rid, prep)
        return preview | {
            "eta": {"p50_minutes": p50, "p90_minutes": round(p50 * 1.35)},
            "restaurant_id": rid,
            "shares": self.shares(),
            "restaurant_name": self.places[rid]["name"],
            "deliver_to": {"line": f"{self.city} city centre", "city": self.city},
        }

    def place_order(self, confirmation_id: str, step_up_ack: str | None = None) -> dict[str, Any]:
        shares = self.shares()
        order = super().place_order(confirmation_id, step_up_ack)
        self.close_group()
        now = datetime.now(UTC)
        order |= {
            "placed_at": now,
            "shares": shares,
            "eta_p50_minutes": 30,
            "eta_p90_minutes": 42,
            "deliver_to": f"{self.city} city centre",
            "timeline": [{"status": "PLACED", "at": now, "note": None}],
            "total_display": f"₹{order['total_paise'] / 100:.2f}",
        }
        return self._now(order)

    def schedule_order(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        order = super().schedule_order(*args, **kwargs)
        order["placed_at"] = datetime.fromisoformat(order["scheduled_for"])
        order["timeline"][0]["status"] = "SCHEDULED"
        return self._now(order)

    def _now(self, order: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(UTC)
        if order["status"] == "SCHEDULED" and now >= order["placed_at"]:
            order["status"] = "PLACED"
            order["timeline"].append({"status": "PLACED", "at": order["placed_at"], "note": None})
        for status, at in due_transitions(
            OrderStatus(order["status"]),
            placed_at=order["placed_at"],
            p50_minutes=30,
            speed=SPEED,
            now=now,
        ):
            order["status"] = status.value
            order["timeline"].append({"status": status.value, "at": at, "note": None})
        elapsed = max(0.0, (now - order["placed_at"]).total_seconds()) / 60 * SPEED
        order["minutes_remaining_p50"] = max(0, round(30 - elapsed))
        order["minutes_remaining_p90"] = max(0, round(42 - elapsed))
        moves = TRANSITIONS[OrderStatus(order["status"])]
        order["can_cancel"] = OrderStatus.CANCELLED in moves
        return order

    def track_order(self, order_id: str | None = None) -> dict[str, Any]:
        latest = super().track_order()
        found = next((o for o in self.orders if o["order_id"] == order_id), latest)
        return self._now(found)

    def cancel_order(self, order_id: str) -> dict[str, Any]:
        order = self.track_order(order_id)
        if order["can_cancel"]:
            order["status"] = "CANCELLED"
            cancelled = {"status": "CANCELLED", "at": datetime.now(UTC), "note": None}
            order["timeline"].append(cancelled)
        return self._now(order)


class Person:
    def __init__(self, diet: str, allergens: list[str], city: str, budget: int | None) -> None:
        self.shop = FullShop(city, "egg" if diet == "eggetarian" else diet, allergens, budget)
        self.state = ConversationState()
        self.line = f"{city} city centre"


people: dict[str, Person] = {}
app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def who(request: Request) -> Person:
    person = people.get(request.headers.get("authorization", "").removeprefix("Bearer "))
    if person is None:
        raise HTTPException(401)
    return person


def join(*args: Any) -> str:
    token = secrets.token_hex(8)
    people[token] = Person(*args)
    return token


@app.post("/api/eval/token")
async def demo(body: dict[str, Any]) -> dict[str, str]:
    return {"token": join(body["diet"], body["allergens"], body["city"], body.get("budget"))}


@app.post("/api/auth/signup")
@app.post("/api/auth/login")
async def account() -> dict[str, str]:
    return {"access_token": join("nonveg", [], "Bengaluru", None), "refresh_token": "dev"}


@app.get("/api/profile")
@app.patch("/api/profile")
@app.post("/api/profile/addresses")
async def profile(request: Request) -> dict[str, Any]:
    p = who(request)
    if request.method != "GET":
        body = await request.json()
        p.line = body.get("line", p.line)
        if request.method == "PATCH":
            args = (body["diet"], body["allergens"], body["city"], body["budget_inr"])
            line, cart = p.line, p.shop.cart
            p.__init__(*args)  # type: ignore[misc]
            p.line, p.shop.cart = line, cart
    s = p.shop
    address = {"id": "1", "label": "Home", "line": p.line, "city": s.city, "is_default": True}
    return {
        "diet": s.profile.diet.value,
        "allergens": sorted(s.profile.allergens),
        "budget_inr": s.budget,
        "city": s.city,
        "addresses": [address],
        "default_address": address,
    }


def city_menu(shop: Shop, restaurant_id: str) -> list[tuple[DishFacts, float]]:
    return [
        (DishFacts(d["id"], d["name"], VegType(d["veg_type"]), d["jain_friendly"],
                   dish_allergens(d["allergens"], d["name"])), d["rating"])
        for d in shop.dishes.values() if d["restaurant_id"] == restaurant_id
    ]  # fmt: skip


@app.get("/api/suggestions")
async def suggestions(request: Request) -> dict[str, Any]:
    shop = who(request).shop
    menu = [d for r in shop.places.values() if r["city"] == shop.city
            for d in city_menu(shop, r["id"])]  # fmt: skip
    part = part_of_day(datetime.now(UTC))
    chips = pick(ranked(City(shop.city), part, None), menu, shop.profile)
    return {"part_of_day": part, "weather": None, "headline": "Good right now", "chips": chips}


groups: dict[str, tuple[Person, list[dict[str, Any]], dict[str, str]]] = {}


def group_of(person: Person) -> str | None:
    return next((code for code, (host, *_) in groups.items() if host is person), None)


def show_group(person: Person) -> dict[str, Any] | None:
    code = group_of(person)
    if code is None:
        return None
    members = groups[code][1]
    own = set(person.shop.profile.allergens)
    return {
        "code": code,
        "expires_at": (datetime.now(UTC) + timedelta(hours=3)).isoformat(),
        "members": members,
        "avoiding": sorted(own.union(*(m["allergens"] for m in members))),
    }


@app.post("/api/groups")
async def start_group(request: Request) -> dict[str, Any] | None:
    person = who(request)
    if group_of(person) is None:
        groups[secrets.token_urlsafe(10)] = (person, [], {})
    return show_group(person)


@app.get("/api/groups/mine")
async def my_group(request: Request) -> dict[str, Any] | None:
    return show_group(who(request))


@app.delete("/api/groups/mine", status_code=204)
async def end_group(request: Request) -> None:
    groups.pop(group_of(who(request)) or "", None)


@app.get("/api/groups/join/{code}")
@app.post("/api/groups/join/{code}")
async def join_group(request: Request, code: str) -> Any:
    if code not in groups:
        body = {"code": "GROUP_NOT_FOUND", "message": "This group order has ended.",
                "hint": "Ask for a new link."}  # fmt: skip
        return JSONResponse({"error": body}, 404)
    members = groups[code][1]
    if request.method == "GET":
        return {"host": "A friend", "names": [m["name"] for m in members]}
    member = {"id": secrets.token_hex(4), **await request.json()}
    members.append(member)
    return {"member_id": member["id"]}


def shares_of(person: Person) -> list[dict[str, Any]]:
    code = group_of(person)
    if code is None or "dish_id" not in groups[code][2]:
        return []
    shop, cart = person.shop, person.shop.view_cart()
    claims = [Claim("You", groups[code][2]["dish_id"])]
    claims += [Claim(m["name"], m.get("dish_id")) for m in groups[code][1]]
    lines = [(d, q, shop.dishes[d]["price"]) for d, q in shop.cart.items()]
    return [
        {"name": s.name, "total_paise": s.total_paise,
         "dish": shop.dishes[s.dish_id]["name"] if s.dish_id else None}
        for s in split_bill(claims, lines, cart["pricing"]["total_paise"])
    ]  # fmt: skip


@app.get("/api/groups/join/{code}/share/{member_id}")
async def my_share(code: str, member_id: str) -> dict[str, Any]:
    host, members, _ = groups[code]
    shares = shares_of(host)
    place = next(i for i, m in enumerate(members, 1) if m["id"] == member_id)
    name = (host.shop.view_cart()["restaurant"] or {}).get("name")
    return {"restaurant": name, **shares[place]} if shares else {"dish": None}


@app.post("/api/groups/mine/plan")
async def plan_group(request: Request) -> Any:
    person = who(request)
    shop, code = person.shop, group_of(person)
    assert code is not None
    people = [
        Member("You", shop.profile.diet, shop.profile.allergens),
        *(Member(m["name"], Diet(m["diet"]), frozenset(m["allergens"])) for m in groups[code][1]),
    ]
    found = plan(people, [
        Place(r["id"], r["name"], r["rating"], shop._distance(r["id"]),
              [Option(f, rating) for f, rating in city_menu(shop, r["id"])])
        for r in shop.places.values() if r["city"] == shop.city
    ])  # fmt: skip
    assert found is not None
    shop.cart = {}
    for choice in found.picks:
        shop.add_to_cart(choice.dish_id)
    groups[code][2]["dish_id"] = found.picks[0].dish_id
    for member, choice in zip(groups[code][1], found.picks[1:], strict=True):
        member["dish_id"] = choice.dish_id
    return found


@app.get("/api/cart")
async def cart(request: Request) -> dict[str, Any]:
    return who(request).shop.view_cart()


@app.patch("/api/cart/items/{dish_id}")
async def set_quantity(request: Request, dish_id: str) -> dict[str, Any]:
    quantity = (await request.json())["quantity"]
    return who(request).shop.add_to_cart(dish_id, quantity, "set")


@app.post("/api/orders/preview")
async def preview(request: Request) -> dict[str, Any]:
    return who(request).shop.preview_order()


@app.get("/api/orders")
async def orders(request: Request) -> list[dict[str, Any]]:
    shop = who(request).shop
    return [shop._now(o) for o in reversed(shop.orders)]


@app.get("/api/orders/{order_id}")
async def order(request: Request, order_id: str) -> dict[str, Any]:
    return who(request).shop.track_order(order_id)


@app.get("/api/orders/{order_id}/stream")
async def stream_order(request: Request, order_id: str) -> StreamingResponse:
    shop = who(request).shop

    async def events() -> AsyncIterator[str]:
        while True:
            order = jsonable_encoder(shop.track_order(order_id))
            yield f"event: order\ndata: {json.dumps(order)}\n\n"
            if order["status"] in ("DELIVERED", "CANCELLED"):
                return
            await asyncio.sleep(2)

    return StreamingResponse(events(), media_type="text/event-stream")


@app.post("/api/orders/{order_id}/cancel")
async def cancel(request: Request, order_id: str) -> dict[str, Any]:
    return who(request).shop.cancel_order(order_id)


@app.get("/api/genie/conversation")
@app.delete("/api/genie/conversation")
async def conversation(request: Request) -> dict[str, Any]:
    person = who(request)
    if request.method == "DELETE":
        person.state = ConversationState()
    return {"messages": [m.model_dump() for m in person.state.messages]}


def parse_time(raw: str | None) -> Any:
    return raw if raw in (None, "now") else datetime.fromisoformat(str(raw))


@app.post("/api/genie/chat")
async def chat(request: Request) -> StreamingResponse:
    person = who(request)
    body = await request.json()
    s = get_settings()
    client = connect(s.llm_base_url, s.llm_api_key.get_secret_value())
    meter = Meter()
    llm = OpenAICompatible(client=client, model=s.llm_model, on_usage=meter.add)
    text = body.get("message") or "Yes, place the order."

    async def stream() -> AsyncIterator[str]:
        deps = Deps(llm, person.shop, Quarantine(llm))
        async for event in run_turn(
            deps,
            person.state,
            text,
            confirm=body.get("confirm"),
            review=body.get("review", False),
            place_at=parse_time(body.get("place_at")),
        ):
            event.data = jsonable_encoder(event.data)
            yield frame(meter.observe(event))

    return StreamingResponse(stream(), media_type="text/event-stream")


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
