# Claude / Codex work split (Days 1–4)

**Claude** owns the safety core, architecture, agent graph and visual design, and reviews
and merges every Codex branch. **Codex** owns well-specified, parallel work with clear
contracts. Codex runs non-interactively (`codex exec`) in its own worktree on a
`codex/<task>` branch. Claude reviews the diff, runs the checks and merges into the day branch.

Numbers refer to commits in the build plan.

| Day | Claude | Codex |
| --- | --- | --- |
| 1 | #1–10 foundations, db, models · #12 allergen ontology · #13 injection screening · #15–17 auth and MCP tokens · #20 isolation tests · #26 menu verdicts · #28 deploy | #11 dataset loader · #14 seed idempotency test · #18 profile · #19 eval token · #21–25 geo, ETA, search, hours · #27 README |
| 2 | #1–5 policy kernel and property tests · #8 add-to-cart checkpoint · #10–13 confirmation protocol and order checkpoint · #17 bypass tests · #18–26 MCP server, tools, envelope · #29 deploy | #6–7 cart service and events · #9 pricing · #14–16 order state machine, simulator, cancellation · #27 MCP e2e tests · #28 rate limits and audit log |
| 3 | #1–11 LangGraph state, ask-vs-act, CP-SAT, gate, quarantine, firewall, prompt · #14–18 web shell, chat, trace, cart, confirmation card (design system) · #23 blocked-item explanations · #26 deploy | #12 SSE event stream · #13 cost/latency ledger · #19–20 tracking push and timeline · #21–22 preference memory, "the usual" · #24 recorded-fixture tests · #25 bounded retries |
| 4 | #2 oracle · #6 red-team generator · #9 top-failure fix · #11 Hinglish · #13 group orders · #19 ARCHITECTURE.md · #25 release | #1 intent loader · #3–5 runner, report, bootstrap CIs · #7 two-model compare · #8 eval CI · #10 results docs · #12 voice · #14 weather · #15 perf · #16 security headers, gitleaks · #17 OTel · #18 coverage · #20–24 docs, demo accounts, uptime, Playwright |

Day 5 was cut down on purpose. Claude built split bills and scheduled orders. Taste training was dropped because the dataset has no orders to learn from, and ordering from a photo because a photo can't show allergens.
