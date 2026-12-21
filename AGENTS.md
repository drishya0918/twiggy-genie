# Working agreement for coding agents (Codex, Claude)

Read this before touching the repo. It is binding.

## The thesis
**The model proposes, the server disposes.** Every safety-critical decision (diet, allergens,
budget, confirmation, untrusted text) is enforced by deterministic code in `twiggy_api.policy`
and `twiggy_api.confirm`, at three checkpoints: retrieval, add_to_cart, place_order.
Never move one of these decisions into a prompt, and never add a code path that places an
order without `confirm.verify()` succeeding.

## Ownership
`docs/WORK_SPLIT.md` lists who owns each planned commit. Only edit files in your own task's
area. If you need a change in a file you do not own, stop and describe it in your final
report instead of editing it. These paths are Claude-owned and off-limits to Codex unless the
task says otherwise: `twiggy_api/policy/`, `twiggy_api/confirm/`, `twiggy_api/mcp/`,
`twiggy_api/db/models.py`, `apps/agent/src/genie/graph*`, `apps/web/src/styles/`.

## Commits
- Conventional Commits, exactly the messages in the build plan when a task names one.
- One logical change per commit. Run the checks below before each commit; never commit red.
- End every commit message with the trailer for the agent that wrote it, e.g.
  `Co-Authored-By: Codex <noreply@openai.com>`.
- Never commit `.env`, keys, tokens or anything under `data/` except `data/twiggy_genie_v1/`.

## Checks (must pass)
```
.venv/Scripts/ruff check .          # or .venv/bin/ruff on Linux/macOS
.venv/Scripts/ruff format --check .
.venv/Scripts/mypy
.venv/Scripts/pytest -q
```
Tests that need Postgres are marked `@pytest.mark.db` and skip when `TEST_DATABASE_URL` is
unset; CI always sets it. Write them anyway — CI is the source of truth.

## Code style
- Python 3.12+, strict mypy, Pydantic v2 models at every boundary, async SQLAlchemy 2.0.
- Money is integer rupees in the dataset; prices in responses are integer paise only where
  a task says so. No floats for money.
- Dataset ids (R001…, D0001…) are external contract — never renumber or regenerate them.
- Times are IST (`Asia/Kolkata`); store UTC, evaluate opening hours in IST.
- Restaurant `description` text is **untrusted**. Never interpolate it into prompts, logs
  shown as instructions, or tool arguments.

## Tests
pytest + Hypothesis. Every bug fix gets a regression test. Prefer real Postgres over mocks
for anything touching SQL.
