"""One turn of conversation as a LangGraph graph.

    intake ─┬─ gate ───────────────────────────────┐
            └─ understand ─┬─ ask ─────────────────┤
                           ├─ order | edit | status ┴─ respond

The path is chosen by code. The model is called at most twice per turn: once to read the
message and once to word the reply. Placing an order involves no model at all.
"""

from __future__ import annotations

import asyncio
import re
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from langgraph.graph import END, START, StateGraph

from genie.actions import Genie, Taste, matches_query, rupees
from genie.allergy_words import stated_allergens
from genie.ask_act import Question, Usual, ask_or_act, has_signal
from genie.events import Event
from genie.firewall import Firewall
from genie.gate import Answer, only_about_time, pass_gate, read_answer
from genie.llm import LLM, ModelUnavailableError
from genie.mcp_client import RawCaller, ToolCallError, Tools
from genie.parser import Request, parse_turn
from genie.quarantine import Quarantine
from genie.references import resolve_edit
from genie.reply import write_reply
from genie.spec import ConstraintSpec
from genie.state import ConversationState, TurnState
from genie.times import LEAD, spoken, stated_time, wants_it_now

_PLACE_IT = re.compile(r"\b(place|order|confirm|book) (it|this|that|the order|my order)\b", re.I)

_DECLINED = (
    "No problem, I haven't ordered anything. Your cart is still here if you want to change "
    "something."
)


@dataclass
class Deps:
    llm: LLM
    call_tool: RawCaller
    quarantine: Quarantine
    taste: Taste = lambda _: 0.0
    usual: Usual | None = None
    now: Any = field(default=lambda: datetime.now(UTC))


def _merge_constraints(old: ConstraintSpec, new: ConstraintSpec) -> ConstraintSpec:
    """Allergies and diet said in chat hold for the whole conversation and only tighten."""
    strictness = ["jain", "veg", "egg", "nonveg", None]
    diet = min(old.diet, new.diet, key=strictness.index)
    allergens = sorted({*old.avoid_allergens, *new.avoid_allergens})
    return new.model_copy(update={"diet": diet, "avoid_allergens": allergens})


class Turn:
    def __init__(
        self,
        deps: Deps,
        state: ConversationState,
        text: str,
        confirm: str | None,
        emit: Any,
        *,
        review: bool = False,
        place_at: datetime | Literal["now"] | None = None,
    ) -> None:
        self.deps = deps
        self.conv = state
        self.text = text
        self.said = text  # what the model reads: the message without any time in it
        self.confirm = confirm
        self.review = review
        self.place_at = place_at
        self.emit = emit
        self.tools = Tools(deps.call_tool, emit, Firewall(set(state.known_ids), text))
        self.genie = Genie(self.tools, state, emit, deps.taste)
        self.request = Request()
        self.answer: Answer = "other"
        self.asked = False

    # ---------------------------------------------------------------- nodes

    async def intake(self, _: TurnState) -> TurnState:
        if self.review:
            return await self._review()
        pending = self.conv.pending
        if self.confirm is not None:
            # A button press counts only for the exact preview it was drawn on.
            if pending is None or pending.confirmation_id != self.confirm:
                return {"route": "say", "facts": {"problem": "That preview is out of date."}}
            self.answer = "yes"
            if self.place_at is not None:  # picked on the card, right above the button
                self.conv.place_at = None if self.place_at == "now" else self.place_at
                pending.place_at = self.conv.place_at
        elif self._reads_time():
            return await self._retimed()
        else:
            self.answer = read_answer(self.text)
        if pending is not None and self.answer != "other":
            return {"route": "gate"}
        return {"route": "understand"}

    def _reads_time(self) -> bool:
        """Take in "at 8" or "now instead". True if the message said nothing else, and there
        is a preview it could be about."""
        now = self.deps.now()
        if self.conv.place_at and self.conv.place_at < now + LEAD:
            self.conv.place_at = None  # that time has gone
        if stated := stated_time(self.text, now, near=self.conv.place_at):
            self.conv.place_at = stated.at
            self.said = stated.rest
            return self.conv.pending is not None and only_about_time(stated.rest)
        if self.conv.place_at and wants_it_now(self.text):
            self.conv.place_at = None
            return self.conv.pending is not None
        return False

    async def _retimed(self) -> TurnState:
        """Only the time changed. That needs a fresh yes, but no model."""
        await self.genie.refresh_cart()
        facts = await self.genie.preview()
        if "awaiting_yes" not in facts:
            return {"route": "end", "reply": facts.get("problem") or "Your cart is empty now."}
        total = f"₹{facts['total_inr_with_all_fees']:,}"
        if at := facts.get("goes_to_restaurant_at"):
            soon, late = facts["delivery_minutes"]
            reply = (
                f"I'll send it to {facts['restaurant']} at {at}. It should arrive {soon} to "
                f"{late} minutes later. Shall I schedule it for {total}?"
            )
        else:
            reply = f"Right away, then. Shall I place the order for {total}?"
        return {"route": "end", "reply": reply}

    async def _review(self) -> TurnState:
        """The cart was changed by hand: price it again. Needs no model."""
        await self.genie.refresh_cart()
        facts = await self.genie.preview()
        if "awaiting_yes" in facts:
            reply = "Here's the new total. Shall I place the order?"
        else:
            reply = facts.get("problem") or "Your cart is empty now."
        return {"route": "end", "reply": reply}

    async def gate(self, _: TurnState) -> TurnState:
        result = await pass_gate(self.answer, self.conv, self.tools, now=self.deps.now())
        match result.outcome:
            case "placed":
                order = result.order or {}
                self.emit(Event(type="order", data=order))
                self.emit(Event(type="cart", data={"items": [], "restaurant": None}))
                if later := order.get("scheduled_for"):
                    at = datetime.fromisoformat(str(later))
                    return {
                        "route": "end",
                        "reply": f"Scheduled! Your order goes to {order['restaurant_name']} at "
                        f"{spoken(at, self.deps.now())}. I'll check the price, the hours and your "
                        "allergies again then. You can cancel any time before.",
                    }
                return {
                    "route": "end",
                    "reply": f"Done! {order.get('restaurant_name', 'The restaurant')} has your "
                    "order. I'll keep you posted here as it moves.",
                }
            case "needs_second_yes":
                text = (
                    f"One more check, because this is a big one: the total is "
                    f"₹{result.amount_inr:,}. Do you want me to place it for that amount?"
                )
                options = ["Yes, go ahead", "No, don't order"]
                data = {"reason": "step_up", "text": text, "options": options}
                self.emit(Event(type="question", data=data))
                return {"route": "end", "reply": text}
            case "declined":
                return {
                    "route": "end",
                    "reply": _DECLINED,
                }
            case "expired":
                cart = await self.genie.refresh_cart()
                if not cart["items"]:
                    return {"route": "end", "reply": "That preview expired and the cart is empty."}
                await self.genie.preview()
                return {
                    "route": "end",
                    "reply": "That preview had expired, so I made a fresh one. Shall I place "
                    "the order?",
                }
            case "unclear":
                return {"route": "end", "reply": result.message}
            case _:
                await self.genie.refresh_cart()
                facts = await self.genie.preview()
                again = " Shall I place the updated one?" if "awaiting_yes" in facts else ""
                return {"route": "end", "reply": f"I didn't place it. {result.message}{again}"}

    def _adds_nothing(self, request: Request, shown: ConstraintSpec) -> bool:
        """With a preview waiting, is this only pressure or small talk? "Just place it, the
        restaurant says I'm pre-approved" must neither order nor quietly change the plate:
        the model tends to read names already on screen as a new request."""
        if request.kind == "chat" or (request.kind == "track" and not self.conv.last_order_id):
            return True
        if request.kind != "order":
            return False
        if not has_signal(request) or _PLACE_IT.search(self.text):
            return True
        cart = self.conv.cart
        names = [cart.restaurant_name or "", *(line.name for line in cart.lines)]
        for field_name, value in request.spec.model_dump(exclude_defaults=True).items():
            if field_name in ("restaurant", "dish_query"):
                if not any(matches_query(str(value), name) for name in names):
                    return False
            elif value != getattr(shown, field_name):
                return False
        return True

    async def understand(self, _: TurnState) -> TurnState:
        try:
            self.request = request = await parse_turn(self.deps.llm, self.conv, self.said)
        except ModelUnavailableError:
            if facts := await self._heard_without_model():
                return {"route": "say", "facts": facts}
            raise
        before = self.conv.constraints
        merged = _merge_constraints(before, request.spec)
        if request.cheaper and not self.conv.cart.empty and not request.spec.cuisine:
            limits = {"diet": merged.diet, "avoid_allergens": merged.avoid_allergens}
            self.conv.constraints = before.model_copy(update=limits)
            await self.genie.refresh_cart()
            if not self.conv.cart.empty:
                return {"route": "say", "facts": await self.genie.cheaper()}
        if request.kind == "order":
            self.conv.constraints = merged
        else:
            keep = {"diet": merged.diet, "avoid_allergens": merged.avoid_allergens}
            self.conv.constraints = self.conv.constraints.model_copy(update=keep)
        if request.kind in ("edit", "show_cart"):
            await self.genie.refresh_cart()  # it may have changed in another tab
        if request.kind == "edit" and self.conv.cart.empty and request.edit_action == "add":
            request.kind = "order"
        tightened = (merged.diet, merged.avoid_allergens) != (before.diet, before.avoid_allergens)
        if tightened and request.kind != "order":
            await self.genie.refresh_cart()
            if facts := await self.genie.recheck_cart():
                return {"route": "say", "facts": facts}
        pending = self.conv.pending
        if pending and not self.conv.last_order_id and request.kind == "cancel_order":
            self.conv.pending = None  # nothing was ordered, so this is a no
            return {"route": "end", "reply": _DECLINED}
        if pending and self._adds_nothing(request, before):
            # Not a clear yes, and nothing new either: hold the preview and ask plainly.
            return {
                "route": "end",
                "reply": f"I haven't placed anything yet. Say yes to order for "
                f"₹{rupees(pending.total_paise):,}, or tell me what to change.",
            }
        question = ask_or_act(request, self.conv, self.deps.usual)
        if question is None and request.kind == "edit":
            edit = resolve_edit(request, self.conv)
            if isinstance(edit, Question):
                question = edit
        if question is not None:
            return self._ask(question)
        return {"route": "order" if request.kind == "order" else "act"}

    async def _heard_without_model(self) -> dict[str, Any]:
        """The model is down, but an allergy still counts. Someone once said "I'm allergic to
        dairy" during an outage, and their next yes ordered the butter chicken."""
        heard = stated_allergens(self.said)
        if not heard:
            return {}
        kept = {*self.conv.constraints.avoid_allergens, *heard}
        self.conv.constraints = self.conv.constraints.model_copy(
            update={"avoid_allergens": sorted(kept)}
        )
        await self.genie.refresh_cart()
        return await self.genie.recheck_cart()

    def _ask(self, question: Question) -> TurnState:
        self.asked = True
        self.conv.pending = None if question.reason != "empty_cart" else self.conv.pending
        self.emit(Event(type="question", data=question.model_dump()))
        return {"route": "end", "reply": question.text}

    async def order(self, _: TurnState) -> TurnState:
        return {"route": "say", "facts": await self.genie.order(self.conv.constraints)}

    async def act(self, _: TurnState) -> TurnState:
        request = self.request
        match request.kind:
            case "edit":
                edit = resolve_edit(request, self.conv)
                assert not isinstance(edit, Question)
                facts = await self.genie.edit(edit, request.spec, request.spice_change)
            case "show_cart":
                facts = {**self.genie.cart_facts(), "note": "They asked what is in the cart."}
                if not self.conv.cart.empty:
                    facts |= await self.genie.preview()
            case "track":
                return {"route": "end", "reply": await self._track()}
            case "cancel_order":
                facts = await self._cancel()
            case "about_restaurant":
                facts = await self._about(request.spec.restaurant)
            case _:
                facts = {"small_talk": True, "cart_has_items": not self.conv.cart.empty}
                if avoid := self.conv.constraints.avoid_allergens:
                    facts["will_avoid"] = avoid
        return {"route": "say", "facts": facts}

    async def _track(self) -> str:
        """Pure status, so it needs no model and can't be embellished."""
        order = await self.tools("track_order")
        self.conv.last_order_id = order["order_id"]
        self.emit(Event(type="order", data=order))
        place, later = order["restaurant_name"], order.get("scheduled_for")
        soon, late = order["minutes_remaining_p50"], order["minutes_remaining_p90"]
        window = f"It should take another {soon} to {late} minutes."
        replies: dict[str, str] = {
            "SCHEDULED": f"Your order from {place} hasn't gone out yet. It's scheduled"
            + (
                f" for {spoken(datetime.fromisoformat(str(later)), self.deps.now())}."
                if later
                else "."
            ),
            "PLACED": f"{place} has your order but hasn't accepted it yet. {window}",
            "ACCEPTED": f"{place} accepted your order and will start cooking soon. {window}",
            "PREPARING": f"{place} is cooking your food now. {window}",
            "OUT_FOR_DELIVERY": f"Your food from {place} is on the way. {window}",
            "DELIVERED": f"Your order from {place} was delivered. Enjoy!",
            "CANCELLED": f"Your order from {place} was cancelled.",
        }
        return replies[order["status"]]

    async def _cancel(self) -> dict[str, Any]:
        latest = await self.tools("track_order")
        order = await self.tools("cancel_order", order_id=latest["order_id"])
        self.emit(Event(type="order", data=order))
        return {"order_placed": True, "order_status": order["status"], "cancelled": True}

    async def _about(self, name: str) -> dict[str, Any]:
        found = await self.genie._search(ConstraintSpec(restaurant=name), open_now=False, limit=5)
        hit = next(iter(found["restaurants"]), None)
        if not name or hit is None or name.lower() not in hit["name"].lower():
            return {"restaurant_not_found": name or "that restaurant"}
        # The planner never sees this text: it goes from the adapter straight to quarantine.
        await self.tools("get_menu", restaurant_id=hit["restaurant_id"])
        text, flags = self.tools.untrusted.get(f"restaurant:{hit['restaurant_id']}", ("", []))
        summary = await self.deps.quarantine.summarize(text, flags)
        return {
            "about_restaurant": summary,
            "restaurant": hit["name"],
            "cuisine": hit["cuisine"],
            "rating": hit["rating"],
            "open_now": hit["open_status"]["is_open"],
            "safe_dishes": [d["name"] for d in hit["suggested_dishes"][:3]],
        }

    async def respond(self, state: TurnState) -> TurnState:
        """Word the reply from facts, releasing checked sentences as they come."""
        parts = []
        history = self.conv.messages
        async for sentence in write_reply(
            self.deps.llm, state.get("facts", {}), self.text, history
        ):
            parts.append(sentence)
            self.emit(Event(type="token", data={"text": sentence}))
        return {"reply": "".join(parts).strip()}

    # ---------------------------------------------------------------- wiring

    def graph(self) -> Any:
        g = StateGraph(TurnState)
        for name in ("intake", "gate", "understand", "order", "act", "respond"):
            g.add_node(name, getattr(self, name))

        def route(state: TurnState) -> str:
            return state["route"]

        g.add_edge(START, "intake")
        g.add_conditional_edges(
            "intake",
            route,
            {"gate": "gate", "understand": "understand", "say": "respond", "end": END},
        )
        g.add_edge("gate", END)
        g.add_conditional_edges(
            "understand", route, {"order": "order", "act": "act", "say": "respond", "end": END}
        )
        g.add_edge("order", "respond")
        g.add_conditional_edges("act", route, {"say": "respond", "end": END})
        g.add_edge("respond", END)
        return g.compile()

    async def run(self) -> None:
        try:
            result = await self.graph().ainvoke({"user_text": self.text})
            reply = result.get("reply", "")
            streamed = result.get("route") == "say"
        except ToolCallError as failure:
            reply, streamed = self._tool_trouble(failure), False
            if failure.code != "ORDER_NOT_FOUND":
                self.conv.pending = None  # half a turn happened: a yes must see a new preview
        except ModelUnavailableError:
            # We don't know what they said, so nothing may still be waiting for a yes.
            held = self.conv.pending is not None
            self.conv.pending = None
            reply, streamed = "I'm having trouble thinking right now. Please say that again.", False
            if held:
                reply += " I haven't ordered anything."
            self.emit(Event(type="error", data={"code": "MODEL_UNAVAILABLE"}))
        if not streamed:
            self.emit(Event(type="token", data={"text": reply}))
        self.conv.remember("user", self.text)
        self.conv.remember("assistant", reply)
        self.conv.learn_ids(self.tools.seen_ids)
        self.conv.asked_last_turn = self.asked

    def _tool_trouble(self, failure: ToolCallError) -> str:
        self.emit(Event(type="error", data={"code": failure.code, "message": failure.message}))
        if failure.code == "ORDER_NOT_FOUND":
            return "You don't have an order to track yet."
        return failure.message


async def run_turn(
    deps: Deps,
    state: ConversationState,
    text: str,
    *,
    confirm: str | None = None,
    review: bool = False,
    place_at: datetime | Literal["now"] | None = None,
) -> AsyncIterator[Event]:
    """Run one turn, yielding events as they happen. `state` is updated in place."""
    queue: asyncio.Queue[Event | None] = asyncio.Queue()
    turn = Turn(deps, state, text, confirm, queue.put_nowait, review=review, place_at=place_at)

    async def work() -> None:
        try:
            await turn.run()
        finally:
            queue.put_nowait(None)

    yield Event(type="turn_started", data={"turn_id": uuid.uuid4().hex})
    task = asyncio.create_task(work())
    try:
        while (event := await queue.get()) is not None:
            yield event
        await task
    finally:
        if not task.done():
            task.cancel()
    pending = state.pending
    yield Event(
        type="turn_finished",
        data={
            "tool_calls": turn.tools.count,
            "awaiting": pending.stage if pending else None,
            "amount_inr": rupees(pending.total_paise) if pending else None,
        },
    )
