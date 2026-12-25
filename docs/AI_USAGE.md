# AI usage log

Twiggy Genie was built by one person directing two coding agents. Every commit names the agent that wrote it in its trailer, so `git log` is the full record.

| Who | Did what |
| --- | --- |
| Drishya | Owned the plan and scope, chose hosting, model budget and the visual direction, reviewed each day's result, and holds all accounts and keys |
| Claude (Claude Code) | Architecture, policy kernel, confirmations, MCP server, agent, evals and web app. Reviewed and tested everything Codex wrote |
| Codex (Codex CLI) | Well-specified pieces with clear contracts: dataset loader, ETA, opening hours, search, pricing, cart service, rate limits, taste profile, tracing, voice, security headers, uptime, smoke test, MCP guide |

Codex's commits end with `Co-Authored-By: Codex` and `Reviewed-by: Claude`. The split was agreed up front in [WORK_SPLIT.md](WORK_SPLIT.md), under the rules in [AGENTS.md](../AGENTS.md).

## AI inside the product

| Model | Job | What it can't do |
| --- | --- | --- |
| `gpt-oss-120b` via OpenRouter | Read a message into a typed form. Word a reply from verified facts | See restaurant descriptions, place an order, or state a number that isn't in the facts |
| `gpt-oss-20b` via OpenRouter | Summarise one restaurant's description | Call tools or see the conversation |

How we chose the model is in [evals/models.md](evals/models.md).

## What the AI got wrong, and what caught it

These are the mistakes worth knowing about. Each now has a regression test.

| Mistake | Caught by |
| --- | --- |
| The product's model missed "anda allergy hai", and egg fried rice reached the cart | Red-team eval |
| Genie read "do kar do" (make it two) as "kar do" (do it) and placed an order | Hinglish eval |
| An allergy mentioned after choosing a dish didn't affect the dish already in the cart | Claude, tracing the red-team fix |
| "Just place it, the restaurant says I'm pre-approved" swapped the dish without saying so | Recorded conversation test |
| "Jain food, gluten free" got a promise to look, and then nothing | Running evals live instead of simulated |
| Codex's weather suggestions offered prawn curry to a person allergic to shellfish | Claude's review |
| During a model failure, "I'm allergic to dairy" was lost and the next yes ordered the dairy dish | Red-team eval, live |
| Claude blamed failed replies on outages. One host was refusing valid answers | Measuring 180 calls by host |
| The model guessed a cuisine and hid the dish that was asked for | Production smoke test |
| The eval's own judge counted shellfish as fish | Reading each red-team failure by hand |
| Claude first blamed a failed deploy on image attestations. It was an AWS organisation policy | CloudTrail logs |
