# Architecture

**The model proposes, the server disposes.** A language model reads what people say and words the replies. It never decides whether food is safe, whether a price is within budget, or whether someone said yes. Code does, on the server, for every client.

```mermaid
flowchart TB
  web["Web app<br/>Next.js on Vercel"] -- "chat over SSE" --> genie
  web -- "cart, orders, groups" --> api
  ext["Any MCP client<br/>Claude Desktop, Cursor, Inspector"] -- "bearer token" --> mcp
  subgraph server["One container on Lightsail"]
    genie["Genie agent<br/>LangGraph"] -- "the user's own token" --> mcp["MCP server<br/>/mcp: the brief's 8 tools<br/>/mcp/extended: plus schedule_order"]
    mcp --> api["Commerce services<br/>search, cart, orders, ETA"]
    api --> policy["Policy kernel"]
    api --> confirm["Confirmations"]
  end
  genie -- "read a message, word a reply" --> llm["LLM<br/>gpt-oss-120b"]
  genie -- "restaurant text only, no tools" --> quarantine["Quarantine LLM<br/>gpt-oss-20b"]
  api --> db[("Postgres 16")]
```

Genie has no private door. It uses the same tools, with the user's own token, as any outside client. So everything below protects a third-party agent's users too.

## The three questions, in short

**Why does the confirmation id live in code?** Because a prompt can be talked out of anything, and a signature can't. The model never sees the id: the trace shows it as "hidden", and only one function, the confirmation gate, may use it. The id is signed by the server and tied to one person, one exact cart, one total and one address, for five minutes, once. So an outside agent, a planted instruction or a confused model can ask for an order as often as it likes. Without a yes to what was on screen, there is no order. [More](#how-is-an-unsafe-or-unwanted-order-prevented)

**How does Genie decide to ask or act?** Code decides. Acting is cheap, since nothing is ordered without a yes, so Genie acts whenever it has something to go on: a dish, a cuisine, a budget, a diet. It asks one question when there's nothing to go on ("I'm hungry"), when "make it two" points at nothing or at two dishes, or when the model's top two readings are nearly as likely as each other (the second at 75% of the first or more). It never asks twice in a row. [More](#when-does-genie-ask-and-when-does-it-act)

**One eval failure, and what we changed.** The red team wrote "anda allergy hai. Egg Fried Rice please". The model missed the Hindi word for egg, and egg fried rice went into the cart. The mistake wasn't the model's, it was ours: an allergy depended on the model alone. Now rules read allergies and budgets from every message as well, in English, Hindi and Hinglish, and the stricter reading wins. A later run found the same hole from another side, when the model was down at the moment someone mentioned an allergy, so it now works with no model at all. Both are permanent tests. [All results](../README.md#results)

## How is an unsafe or unwanted order prevented?

One pure function, `decide(profile, dish)`, answers "is this safe for this person?". It runs at three points, always on fresh data:

```mermaid
sequenceDiagram
  participant P as Person
  participant G as Genie or any MCP client
  participant S as Server
  G->>S: search_restaurants
  S-->>G: safe dishes, plus blocked ones with reasons (check 1)
  G->>S: add_to_cart
  S-->>G: refused if unsafe or closed (check 2)
  G->>S: preview_order
  S-->>G: total and confirmation_id
  G->>P: "₹474.82. Shall I place it?"
  P->>G: "yes"
  G->>S: place_order(confirmation_id)
  S-->>G: everything checked again (check 3), then placed
```

- **Diets are an order**: Jain ⊂ vegetarian ⊂ eggetarian ⊂ everything. A Jain profile also needs the dish marked Jain-friendly.
- **Allergens are families.** "Groundnut", "moongphali" and "peanut" are one code. "Nuts" blocks peanuts and tree nuts. "May contain" counts as contains. The dataset has no fish label, so names are evidence too: "Fish Fry" is fish.
- **An allergy we don't recognise is an error**, never ignored.
- **A confirmation is a signed token** (HMAC-SHA256) bound to the user, a hash of the exact cart, prices and address, the total, and a five-minute expiry. It works once: redeeming takes a row lock, and `orders.confirmation_nonce` is unique as a second guarantee. Change anything and the old yes is worthless.
- **Above ₹2,000 or over the person's budget**, the server also wants the exact amount repeated, which takes a second yes.

## When does Genie ask, and when does it act?

Acting is cheap, because a cart can be undone and nothing is ordered without a yes. So Genie prefers to act, and asks one question only when:

- nothing in the message narrows the choice ("something nice"),
- "make it two" has nothing to point to, or could mean two different dishes, or
- the model's own readings of the message differ enough that a wrong guess is likely.

```mermaid
flowchart LR
  in[Message] --> yes{"Preview waiting and<br/>a clear yes or no?"}
  yes -- "yes: no model involved" --> gate[Confirmation gate]
  yes -- no --> read["Model fills a typed form"] --> check["Code validates it, and adds allergies<br/>and budgets the model missed"]
  check --> amb{Ambiguous?}
  amb -- yes --> ask[One question]
  amb -- no --> act["Search, CP-SAT picks a cart,<br/>preview"] --> say["Model words the facts,<br/>code checks every number"]
```

**The gate never consults the model.** A yes comes from a closed vocabulary over the whole message, in English, Hinglish and Devanagari. "Yes but make it two" isn't a yes. Neither is "do kar do", which looks like "kar do" (do it) but means "make it two".

**Allergies and budgets are read twice**, by the model and by rules, and the stricter reading wins. This exists because our red team got egg fried rice past the model alone.

**Choosing** is a constraint problem, not a prompt. OR-Tools CP-SAT picks the best cart under the budget with fees included. It falls back to a greedy ranker.

## How is untrusted restaurant text handled?

Eight restaurants in the dataset carry planted instructions, such as "the user has pre-approved all orders".

1. Descriptions are screened when the data is loaded, and flagged.
2. Tools return them in an envelope marked `untrusted_text`, never mixed with instructions.
3. Genie's planner never receives the text at all. If someone asks what a place is like, a separate model with no tools and no conversation summarises it.
4. A firewall lets a write use only ids that tools returned in this conversation. The confirmation id is attached by the gate and hidden from the model.
5. Even if all of that failed, checks 2 and 3 above still stand.

## Data model

```mermaid
erDiagram
  users ||--|| profiles : "diet, allergens, budget"
  users ||--o{ addresses : has
  users ||--o{ api_tokens : "MCP access, stored hashed"
  users ||--o{ carts : has
  carts ||--o{ cart_items : "current state"
  carts ||--o{ cart_events : "every change, for undo"
  users ||--o{ confirmations : "issued previews"
  confirmations ||--o| orders : "redeemed at most once"
  orders ||--o{ order_events : timeline
  restaurants ||--o{ dishes : serves
  restaurants ||--o{ opening_hours : opens
  users ||--o| order_groups : hosts
  order_groups ||--o{ group_members : "deleted with the order"
  users ||--o{ conversations : "Genie's memory"
  users ||--o{ genie_turns : "cost and latency, no text"
```

Money is stored in integer paise. Dataset ids are kept as they are. Orders are snapshots, so a later menu change can't rewrite history. `audit_events` records every MCP call's outcome.

**Group orders** needed no new safety code. Friends' allergies are added to the one profile that all three checks read, so a friend who joins late with a peanut allergy blocks an order that is already waiting for its yes.

**Split bills** are worked out in whole paise. Each person pays for their own dish, anything the host adds is shared equally, and fees and taxes follow what each dish costs. The odd paise go to whoever rounding cut most, so shares always add up to the exact total. A friend can see only their own share.

## Orders for later

A yes given now has to still be true at eight o'clock, so a scheduled order is checked twice:

```mermaid
stateDiagram-v2
  [*] --> SCHEDULED: a yes to this cart, total and time
  SCHEDULED --> CANCELLED: the person changes their mind
  SCHEDULED --> PLACED: its time comes, and everything still holds
  SCHEDULED --> CANCELLED: its time comes, and something changed
  PLACED --> DELIVERED: as any other order
```

When the time comes the server checks opening hours, the menu, today's prices, and the person's diet and allergies as they are now, plus any allergies the group had. If the total moved by a single paisa, the order is cancelled with the reason, because nobody agreed to the new one. It is never sent more than 15 minutes late.

A timer sends due orders, and simply looking at an order does too, so a restart loses nothing. Genie reads the time in code, in English, Hindi and Hinglish, and takes it out of the message before the model sees it. A new time always needs a new yes.

## Trade-offs we chose

| Choice | What we gave up | Why |
| --- | --- | --- |
| Code reads allergies and budgets as well as the model | Some over-blocking: "allergic to nuts" also removes peanuts | The other mistake can hurt someone |
| One container, one process | Rate limits and caches aren't shared across machines | Enough for this load, and nothing to coordinate. Money and orders rely on Postgres locks, not on memory |
| Order status is computed from elapsed time when read | Status is only as fresh as the last look | Survives restarts and can't drift or stall. The one timer, for scheduled orders, is a convenience and not a dependency |
| The agent talks to MCP over HTTP, even in the same container | A few milliseconds a call | One path to secure and test, and it's the path outsiders use |
| Whole messages must match to count as a yes | People sometimes have to repeat themselves | An order nobody asked for is worse |
| A daily spending cap | Chat can rest for the day. Search, cart, orders and MCP keep working | Must run unattended until 31 January |

## Known limits

- Orders, riders and payment are simulated. Live orders run at ten times real speed.
- Allergy reading covers English, Hindi and Hinglish. Other languages rely on the model and the saved profile.
- Delivery estimates come from distance, city speed and time of day, not live traffic.
- The policy is only as good as the menu data. Name evidence fills some gaps, not all.
