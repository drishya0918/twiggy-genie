# Twiggy Genie

An AI food-ordering agent for finding meals, building carts, and placing orders.

**The model proposes, the server disposes.** Deterministic server checks enforce diet, allergens, budget, confirmation, and the handling of untrusted text.

```text
Model proposes → retrieval check → add_to_cart check → place_order check → order
```

## Quick start

Use Python 3.12+ and Docker Compose. From the repo root, run these commands in a POSIX shell.

```sh
docker compose up -d
python -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`. Set `JWT_SECRET` and `CONFIRM_HMAC_SECRET` in `.env` before starting the API. Set the example CORS value to a JSON list, such as `CORS_ORIGINS=["http://localhost:3000"]`.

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

```sh
curl -fsS http://localhost:8000/api/eval/token \
  -X POST \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

The endpoint returns `{"token":"tg_..."}`. Send it as `Authorization: Bearer tg_...` when calling `/mcp`, coming Day 2.

The eight MCP tools are `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, and `cancel_order`.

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
| Policy kernel | 🚧 Coming Day 2 | `twiggy_api.policy` |
| Confirmation tokens | ⏳ Coming Day 2 | `twiggy_api.confirm` |
| MCP server | ⏳ Coming Day 2 | `/mcp` |
| Genie agent | ⏳ Planned | `apps/agent/` |
| Web app | ⏳ Planned | `apps/web/` |
| Evals | ⏳ Planned | `packages/evals/` |

## Repo layout

- `apps/api/` — Commerce API, migrations, and tests
- `apps/agent/` — Genie agent
- `apps/web/` — Web app
- `packages/evals/` — Evaluation harness
- `data/twiggy_genie_v1/` — Seed dataset

## How this was built

Claude and Codex share implementation and review under the [work split](docs/WORK_SPLIT.md) and [coding agreement](AGENTS.md).
