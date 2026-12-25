# AI usage log

Twiggy Genie was led by Drishya Kumar, who directed two coding agents. The agents wrote the code. Every commit names the agent that wrote it in its trailer, so `git log` is the full record.

## What Drishya did

**Set the plan and the architecture's direction.** The project started from Drishya's five-day plan. It fixed the central idea, that the model proposes and the server disposes, along with the policy kernel, three checkpoints, signed confirmations, the separate model for untrusted text, the stack and the order of work.

**Made the decisions**

| Decision | Why it mattered |
| --- | --- |
| Split the work between Claude and Codex, with one reviewing the other | Codex's mistakes were caught before they were merged |
| One commit per planned item, each with its tests | Asked for after Day 2 had too few. It made the history readable |
| Lightsail with its own registry, when the first hosting route was blocked | Got the server live and kept it at a fixed monthly price |
| OpenRouter, within a $4 budget | Set the limit that the model choice and the daily caps had to fit |
| Test users may order at any hour | Graders can test at night |
| The look: dark, round plates, serif headlines, glossy red | Chosen with a reference image, and followed throughout |
| Day 5: split bills and scheduled orders, not photo ordering or taste training | Kept to features that could be finished and trusted |

**Tested the live app, and found what the tests missed**

| Found by Drishya | What changed |
| --- | --- |
| The microphone stopped at the first pause | It now listens until you stop it |
| A blocked-microphone message appeared in Firefox | Missing speech models get their own message |
| Firefox asked for an unexplained download | A short note explains it first |
| Orders was slow to show an order just placed | Orders opened mid-order now shows it at once |
| Genie's voice couldn't be changed | A voice menu with samples |

**Ran the final review.** Drishya's grader checklist of 15 tasks caught two problems before release: nine MCP tools where the brief names eight, and an improvised answer to a vague request.

Drishya also holds all the accounts and keys.

## What the coding agents did

| Agent | Did what |
| --- | --- |
| Claude (Claude Code) | Detailed design and code for the policy kernel, confirmations, MCP server, agent, evals and web app. Reviewed and tested everything Codex wrote |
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
