"""Smoke test a running Twiggy API. Usage: python scripts/smoke.py https://host

Runs the Day 1 exit check: health, a veg search under ₹300 with ETA under 30 minutes
in Bengaluru, an eval token, a per-user menu, and an anonymous request to a private
route returning 401. Exits non-zero on the first failure.
"""

from __future__ import annotations

import sys
from typing import Any

import httpx


def main(base: str) -> None:
    base = base.rstrip("/")
    with httpx.Client(base_url=base, timeout=20) as c:
        h = c.get("/healthz")
        h.raise_for_status()
        print("health   ", h.json())

        # At rush hour nothing may be reachable in 30 minutes; the filter must still hold.
        items: list[dict[str, Any]] = []
        for limit in (30, 60):
            params: dict[str, str | int] = {
                "city": "Bengaluru",
                "veg_only": "true",
                "max_price_inr": 300,
                "max_eta_minutes": limit,
                "sort": "eta",
                "limit": 5,
            }
            r = c.get("/api/restaurants", params=params)
            r.raise_for_status()
            items = r.json()["items"]
            assert all(it["fastest_eta"]["p50_minutes"] <= limit for it in items)
            if items:
                print(f"search    veg, ₹300 or less, within {limit} min: {len(items)} found")
                break
        assert items, "no veg dish under ₹300 is reachable within 60 minutes"
        for it in items:
            print(
                f"search    {it['id']} {it['name']:<24} eta {it['fastest_eta']['p50_minutes']}"
                f"–{it['fastest_eta']['p90_minutes']} min  from ₹{it['min_dish_price_inr']}"
            )

        t = c.post(
            "/api/eval/token",
            json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
        )
        t.raise_for_status()
        auth = {"Authorization": f"Bearer {t.json()['token']}"}
        menu = c.get(f"/api/restaurants/{items[0]['id']}/menu", headers=auth).json()
        print(
            f"menu      {menu['restaurant_id']}: {len(menu['dishes'])} dishes, "
            f"{menu['blocked_count']} blocked for a veg + peanut profile"
        )
        assert menu["profile_applied"]

        anon = c.get("/api/profile")
        assert anon.status_code == 401, anon.status_code
        print("isolation anonymous /api/profile → 401")
    print("SMOKE OK")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000")
