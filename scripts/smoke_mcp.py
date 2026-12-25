"""Drive a full order through a running server's /mcp with the official SDK client.

Usage: python scripts/smoke_mcp.py https://host   (creates a throwaway eval user)

Checks auth, the eight tools, a policy refusal, the whole order flow, replay protection
and cancellation. Exits non-zero on the first failure.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from typing import Any

import httpx2
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client

TOOLS = (
    "search_restaurants get_menu add_to_cart view_cart "
    "preview_order place_order track_order cancel_order"
)


async def main(base: str) -> None:
    base = base.rstrip("/")
    async with httpx2.AsyncClient(timeout=30) as http:
        anonymous = await http.post(f"{base}/mcp", json={})
        assert anonymous.status_code == 401, anonymous.status_code
        profile = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 1500}
        r = await http.post(f"{base}/api/eval/token", json=profile)
        r.raise_for_status()
        http.headers["Authorization"] = f"Bearer {r.json()['token']}"

        async with Client(streamable_http_client(f"{base}/mcp", http_client=http)) as mcp:

            async def call(tool: str, expect_error: str | None = None, **args: Any) -> Any:
                started = time.perf_counter()
                res = await mcp.call_tool(tool, args)
                ms = (time.perf_counter() - started) * 1000
                if expect_error:
                    text = res.content[0].text  # type: ignore[union-attr]
                    assert res.is_error, f"{tool} should have been refused"
                    assert json.loads(text[text.index("{") :])["error"]["code"] == expect_error
                    print(f"{tool:<20}{ms:6.0f} ms  refused: {expect_error}")
                    return None
                assert not res.is_error, res.content
                print(f"{tool:<20}{ms:6.0f} ms  ok")
                return res.structured_content

            tools = {t.name for t in (await mcp.list_tools()).tools}
            assert tools >= set(TOOLS.split()), tools
            found = await call("search_restaurants", max_price_inr=300, open_now=True)
            if not found["restaurants"]:
                print("Every restaurant is closed right now, so the order flow was NOT tested.")
                sys.exit(2)
            hit = found["restaurants"][0]
            menu = await call("get_menu", restaurant_id=hit["restaurant_id"])
            blocked = [d["id"] for d in menu["dishes"] if not d["verdict"]["allowed"]]
            if blocked:
                await call("add_to_cart", expect_error="POLICY_BLOCKED", dish_id=blocked[0])
            await call("add_to_cart", dish_id=hit["suggested_dishes"][0]["dish_id"])
            await call("view_cart")
            cid = (await call("preview_order"))["confirmation_id"]
            await call("place_order", expect_error="CONFIRMATION_INVALID", confirmation_id="yes")
            order = await call("place_order", confirmation_id=cid)
            await call("place_order", expect_error="CONFIRMATION_USED", confirmation_id=cid)
            await call("track_order")
            done = await call("cancel_order", order_id=order["order_id"])
            assert done["status"] == "CANCELLED"
    print("MCP SMOKE OK")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"))
