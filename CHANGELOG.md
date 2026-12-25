# Changelog

## 1.1.1 (25 December 2026)

- **MCP.** `/mcp` serves exactly the brief's eight tools again. Our own `schedule_order` moved to `/mcp/extended`.
- **Voice.** The microphone waits through pauses until you stop it. You can choose Genie's voice. Firefox users are told about its speech model download.
- **Fixed.** An order that was still being placed didn't show up on the Orders page. "I'm hungry" now gets the one clarifying question.
- **For graders.** `python scripts/grader_check.py` runs 15 tasks against the live server.

## 1.1.0 (25 December 2026)

- **Orders for later.** Say "tomorrow at 8" or "kal raat 8 baje", or pick a time on the card. Everything is checked again when the time comes, and the order is cancelled with a reason if anything changed. New MCP tool: `schedule_order`.
- **Split bills.** Group orders show what each person owes, exact to the paisa. Friends see their own plate and share on their phone.
- **Safer when the model fails.** An allergy is kept and the cart re-checked without it, and nothing stays waiting for a yes. A second model takes over when the first is down.
- **Fixed.** About one message in 45 failed because one host refused valid answers. Genie also sometimes couldn't find a dish it then offered, because the model had guessed a cuisine.

## 1.0.0 (24 December 2026)

The first complete release.

- **Safety core.** Policy kernel with a diet lattice and allergen families, enforced at search, cart and order. Signed, single-use confirmations. A second yes above ₹2,000 or the person's budget.
- **MCP server.** Eight tools over Streamable HTTP with a token per user, usable by any client.
- **Genie.** Streaming chat that understands English, Hindi and Hinglish, picks carts with a constraint solver, and can't place an order without a clear yes.
- **Web app.** Chat with visible checks, live cart, confirmation, order tracking, voice in and out, group orders by link, and suggestions for the time and weather.
- **Evals.** 40 sample intents, 55 attacks and 20 Hindi and Hinglish conversations, judged in code and replayed on every pull request.
- **Operations.** Spending caps, rate limits, audit log, tracing, secret scanning, uptime checks and a production smoke test.
