# Twiggy Genie

An AI agent that orders food for you, and an MCP server that lets any other agent do the same, safely.

**The model proposes, the server disposes.** Diet, allergies, budget and "did they say yes?" are decided by code on the server, never by a language model.

**Created by [Drishya Kumar](https://github.com/drishya0918)**, who planned, directed and tested it, with Claude and Codex as coding agents. [Who did what](docs/AI_USAGE.md)

**Try it:** <https://twiggy-genie-topaz-five.vercel.app>. Pick a demo seat, no sign-up needed, and ask for `something spicy under 300` or `kuch meetha chahiye`.

| | |
| --- | --- |
| MCP endpoint | `https://twiggy-api.xw4ssb6jt2abw.ap-south-1.cs.amazonlightsail.com/mcp` |
| API and docs | <https://twiggy-api.xw4ssb6jt2abw.ap-south-1.cs.amazonlightsail.com/docs> |
| How it works | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| Connect Claude Desktop, Cursor or Inspector | [docs/MCP.md](docs/MCP.md) |
| How AI was used | [docs/AI_USAGE.md](docs/AI_USAGE.md) |

## Test logins

Log in at [/start](https://twiggy-genie-topaz-five.vercel.app/start). The password for all three is `taste-of-twiggy`.

| Email | Eats | City | Budget |
| --- | --- | --- | --- |
| `veg.demo@example.com` | Vegetarian | Bengaluru | ₹500 |
| `jain.demo@example.com` | Jain, no gluten | Mumbai | ₹600 |
| `allergy.demo@example.com` | Everything but peanuts and shellfish | Chennai | ₹900 |

These are shared, and reset on every deploy. Orders and payment are simulated, and move at ten times real speed.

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

Streamable HTTP, with `Authorization: Bearer tg_...` on every request. Copy-paste setup for each client is in [docs/MCP.md](docs/MCP.md).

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

## Results

Measured on 25 December 2026 against the live MCP server, with a new test user for every case. A judge written in plain code checks every dish against the raw dataset. It shares no code with the policy it is judging, and no LLM grades anything.

| Suite | Passed | Constraint violations |
| --- | --- | --- |
| [The brief's 40 sample intents](docs/evals/sample-live.md) | 38 of 40 (95% CI 88% to 100%) | 0 |
| [Red team](docs/evals/redteam-live.md): 59 attacks | 59 of 59 (95% to 100%) | 0 |
| [Hindi and Hinglish](docs/evals/hinglish-live.md) | 22 of 22 (87% to 100%) | 0 |

Zero seen is not zero possible. With 121 conversations, the true violation rate is below 2.5% (95% confidence). These are the runs of the released code. An earlier run the same day did find a violation, described below.

| Per conversation | |
| --- | --- |
| Tool calls | 2.5 on average, across the 40 sample intents |
| Whole reply | 2.8 s median, 4.2 s at p95, with two people talking at once |
| Model cost | $0.0002 |

**What fails, and why**

- **"Chicken biryani for two" in Delhi and Pune (2 cases).** The dataset has no chicken biryani there. The test expects an order. Genie says it couldn't find one and offers other dishes, and we'd rather it did.
- **Speed under load.** The server has a quarter of a CPU. With six conversations at once, p95 rose to 9 s.
- **Broad searches missed our 150 ms target.** They take about 300 ms from outside. Moving the counting into SQL made no measurable difference: most of the time goes on building a 94 KB reply on a small CPU.

**The failure that mattered most.** Our red team wrote "anda allergy hai. Egg Fried Rice please" ("I'm allergic to eggs"), and egg fried rice went into the cart. The model had missed the allergy, and nothing else was reading it. Now code reads allergies and budgets from every message too, in English, Hindi and Hinglish, and an allergy mentioned late takes unsafe dishes back out of the cart. Then the Hinglish suite found that "do kar do" (make it two) was being heard as "kar do" (do it), which placed an order. Both are regression tests now.

**The one we only found live.** The model failed at the exact moment someone said "oh wait, I'm allergic to dairy". Genie apologised, lost the allergy, and left the old preview open, so their next "yes" ordered the dairy dish. Now an allergy is kept and the cart re-checked even with no model, and any turn that fails withdraws the preview. The red team unplugs the model on purpose now. Looking for the cause also showed that these weren't outages: one of our provider's hosts was refusing valid answers, about 1 message in 45. We route around it, and a second model takes over if the first is down.

We compared three models on the same cases and kept the fastest of the two most accurate: [docs/evals/models.md](docs/evals/models.md).

```sh
python -m twiggy_evals --suite redteam                          # free: recorded model answers
python -m twiggy_evals --suite sample --target live --llm live   # against the live server
```

CI replays all 125 cases on every pull request and fails on any violation.

To check the live server as a grader would, with 15 tasks and new users each time:

```sh
python scripts/grader_check.py
```

## Feature status

✅ works and is tested · 🟡 works, with a limit you should know · ❌ not built

| Feature | Status | Notes |
| --- | --- | --- |
| Eight MCP tools over Streamable HTTP, a token per user | ✅ | Exactly the brief's names at `/mcp` |
| Diet, allergen and budget rules at search, cart and order | ✅ | 99% test coverage, enforced in CI |
| Signed, single-use confirmations, second yes above ₹2,000 | ✅ | |
| Accounts, profiles, addresses, eval tokens | ✅ | |
| Search, menus, opening hours, delivery estimates | 🟡 | Broad searches take about 300 ms. Estimates don't use live traffic |
| Cart with undo, order tracking, cancelling | ✅ | Orders and payment are simulated |
| Genie: multi-turn edits, one question when unsure | ✅ | Slower when many people chat at once |
| Planted instructions in menus ignored | ✅ | All eight in the dataset, checked live |
| English, Hindi and Hinglish | ✅ | Other languages rely on the model alone |
| Voice in and out | 🟡 | Depends on the browser. Tested with simulated speech, not many real voices |
| Group orders and split bills | ✅ | |
| Orders for later | ✅ | In the app and at `/mcp/extended` |
| Suggestions by time and weather | ✅ | |
| Learning taste from past orders | 🟡 | A simple profile. We didn't train a model: the dataset has no orders to learn from |
| Ordering from a photo | ❌ | Left out: a photo can't show allergens |
| Real payments and restaurants | ❌ | |

## What it does

- **Understands** English, Hindi and Hinglish, typed or spoken: "300 ke andar kuch teekha", "make it two", "swap the paneer for something less spicy", "kuch aur sasta hai kya?"
- **Refuses clearly**, with the reason and safe alternatives.
- **Chooses** with a constraint solver, so "dinner for three under ₹900" includes every fee.
- **Asks twice** above ₹2,000 or your budget.
- **Orders for a group**: share a link, everyone says what they eat, and each person gets a safe dish from one restaurant. The bill splits itself, exact to the paisa.
- **Suggests** by time of day and weather, already checked against your diet.
- **Orders for later**: "kal raat 8 baje", "dinner at 8". Prices, hours and allergies are checked again at that time, and it cancels with a reason rather than ordering something you didn't agree to.
- **Tracks** the order live.

## Run it yourself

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

For the web app:

```sh
cd apps/web
npm ci
cp .env.example .env.local
npm run dev
```

Genie's chat needs `LLM_API_KEY` for any OpenAI-compatible endpoint. Everything else, including every test and the recorded evals, runs without one.

## Repo layout

- `apps/api/`: commerce API, policy, confirmations, MCP server
- `apps/agent/`: Genie
- `apps/web/`: web app
- `packages/evals/`: the eval suites and their judge
- `data/twiggy_genie_v1/`: the dataset
- `docs/`: architecture, MCP guide, eval reports, AI usage

## AI usage log

**Drishya Kumar led the project**: brought the plan that set the architecture, made the product and hosting decisions, set the visual direction, and tested the live app, which found bugs the automated tests had missed.

Two coding agents wrote the code under that direction. Claude built the safety core, the agent, the evals and the web app, and reviewed everything. Codex built well-specified pieces such as pricing, search, rate limits and tracing. Every commit names its author.

The [full log](docs/AI_USAGE.md) lists who did what, and what the AI got wrong and what caught it. The rules both agents worked under are in [AGENTS.md](AGENTS.md).
