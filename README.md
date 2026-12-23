# Twiggy Genie

An AI food-ordering agent for finding meals, building carts, and placing orders.

**The model proposes, the server disposes.** Deterministic server checks enforce diet, allergens, budget, confirmation, and the handling of untrusted text.

```text
Model proposes → retrieval check → add_to_cart check → place_order check → order
```

**Live app:** <https://twiggy-genie-topaz-five.vercel.app>. Pick a demo seat to try it without signing up.

**Live API:** <https://twiggy-api.xw4ssb6jt2abw.ap-south-1.cs.amazonlightsail.com> ([docs](https://twiggy-api.xw4ssb6jt2abw.ap-south-1.cs.amazonlightsail.com/docs)). MCP endpoint: `/mcp` on the same host.

## Quick start

Use Python 3.12+ and Docker Compose. From the repo root, run these commands in a POSIX shell.

```sh
docker compose up -d
python -m venv .venv
. .venv/bin/activate
pip install -e ".[dev,agent]"
cp .env.example .env
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`. Set `JWT_SECRET` and `CONFIRM_HMAC_SECRET` in `.env` before starting the API.

```sh
alembic upgrade head
python -m twiggy_api.seed
uvicorn twiggy_api.main:app --reload
```

Run the checks from the repo root in a shell with `sh` available.

```sh
TEST_DATABASE_URL=postgresql+asyncpg://twiggy:twiggy@localhost:5432/twiggy_test sh scripts/check.sh
```

## Getting a test token

`diet` is `veg`, `jain`, `eggetarian` or `nonveg`. Every call creates a fresh user.

```sh
HOST=https://twiggy-api.xw4ssb6jt2abw.ap-south-1.cs.amazonlightsail.com
curl -fsS $HOST/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
# {"token":"tg_..."}
```

Test users can order at any time of day. Everyone else is held to each restaurant's opening hours, and nobody can order from a restaurant marked `is_open: false`.

## Connecting an MCP client

The server speaks Streamable HTTP at `/mcp` and needs `Authorization: Bearer tg_...` on every request.

```json
{
  "mcpServers": {
    "twiggy": {
      "type": "http",
      "url": "https://twiggy-api.xw4ssb6jt2abw.ap-south-1.cs.amazonlightsail.com/mcp",
      "headers": { "Authorization": "Bearer tg_..." }
    }
  }
}
```

| Tool | What it does |
| --- | --- |
| `search_restaurants` | Finds restaurants with dishes that are safe for the user, and explains blocked matches |
| `get_menu` | Full menu with an allowed or blocked verdict per dish |
| `add_to_cart` | Adds a dish, sets its quantity (0 removes it), or switches restaurant |
| `view_cart` | Items, fees, taxes, total and budget status |
| `preview_order` | Prices the cart and returns a `confirmation_id` valid for 5 minutes |
| `place_order` | Needs that `confirmation_id`; works once, and only if nothing changed |
| `track_order` | Status, timeline and remaining time |
| `cancel_order` | Works until the kitchen starts preparing |

Totals over ₹2,000, or over the user's budget, return `STEP_UP_REQUIRED` until `place_order` is called again with the exact amount in `step_up_ack`. Every error has a code and a hint that says how to recover.

`python scripts/smoke_mcp.py $HOST` runs a full order against a live server.

## Feature status

| Feature | Status | Where |
| --- | --- | --- |
| Dataset loader | ✅ Available | `twiggy_api.seed` |
| Allergen ontology with name inference | ✅ Available | `twiggy_api.policy.ontology` |
| Injection screening | ✅ Available | `twiggy_api.policy` |
| Auth with refresh rotation | ✅ Available | `twiggy_api.auth` |
| MCP API tokens | ✅ Available | `twiggy_api.auth.api_tokens` |
| Eval token | ✅ Available | `POST /api/eval/token` |
| User profiles and addresses | ✅ Available | `/api/profile` |
| ETA P50/P90 | ✅ Available | `twiggy_api.commerce.eta` |
| Opening hours in IST | ✅ Available | `twiggy_api.commerce.hours` |
| Restaurant and dish search | ✅ Available | `twiggy_api.commerce.search` |
| Policy kernel (diet, allergens, budget step-up) | ✅ Available | `twiggy_api.policy` |
| Single-use confirmation tokens | ✅ Available | `twiggy_api.confirm` |
| Event-sourced cart with undo | ✅ Available | `/api/cart` |
| Orders, tracking simulator, cancellation | ✅ Available | `/api/orders` |
| MCP server with 8 tools | ✅ Available | `/mcp` |
| Rate limits and audit log | ✅ Available | `twiggy_api.ops` |
| Genie agent (LangGraph, CP-SAT, confirmation gate, quarantine, firewall) | ✅ Available | `apps/agent/` |
| Streaming chat, cost ledger and daily spending caps | ✅ Available | `/api/genie/chat` |
| Live order tracking over SSE | ✅ Available | `/api/orders/{id}/stream` |
| Web app | ✅ Available | `apps/web/` |
| Evals | ⏳ Planned | `packages/evals/` |

## Repo layout

- `apps/api/` — Commerce API, migrations, and tests
- `apps/agent/` — Genie agent
- `apps/web/` — Web app
- `packages/evals/` — Evaluation harness
- `data/twiggy_genie_v1/` — Seed dataset

## How this was built

Claude and Codex share implementation and review under the [work split](docs/WORK_SPLIT.md) and [coding agreement](AGENTS.md).
