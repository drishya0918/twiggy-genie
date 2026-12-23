# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Next.js, Tailwind CSS and Server-Sent Events, hosted on Vercel (from the build plan). The API is FastAPI on AWS Lightsail.

## Users

People in six Indian cities (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune) ordering a meal by chatting, often hungry, often on a phone, in English or Hinglish. Many have a hard limit: Jain or vegetarian food, an allergy, a budget. Secondary: competition graders who open the live site in a private window and need to see it work within two minutes.

## Product Purpose

Genie turns "something spicy under 300, no peanuts" into a checked cart, shows exactly what a yes will order, and places it only after that yes. Success is a safe, correct order in a few short messages.

## Positioning

The model proposes, the server disposes. Diet, allergies, budget and confirmation are enforced by code, not by the assistant, so it can't be talked out of them, and it can show why each dish was allowed or refused.

## Operating Context

One conversation with a live cart beside it. A turn takes two to five seconds and calls one to four tools. Orders move through PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY and DELIVERED in about three minutes, because delivery is simulated at ten times real speed.

## Capabilities and Constraints

- Streaming replies, a visible trace of every tool call, live cart, itemized price, five-minute single-use confirmation, a second confirmation above ₹2,000 or over budget, P50 to P90 delivery range, cancellation before PREPARING.
- Prices, allergens and verdicts are shown from server data, never from the assistant's words.
- Restaurant descriptions are untrusted and never presented as the app's own voice.
- The dataset has no photos of dishes or restaurants. Photos are free-licensed stock, credited, and labelled as serving suggestions.
- No real payment or delivery takes place. Say so.

## Brand Commitments

The name is Twiggy; the assistant is Genie. It must not look like Swiggy or any other delivery brand. The owner wants it to be extraordinarily beautiful, and pinned the look on 23 Dec 2026 with a reference image ("need something like this, it should look cool and attractive like this"): dark charcoal, large round plates of food as the hero, a graceful serif headline, glossy red pill buttons, and dish cards whose plate rises out of the top edge. Take the look, not that brand's name, photos, ratings or reviews.

## Evidence on Hand

120 restaurants and 3,000 dishes from the competition dataset. No testimonials, press or usage numbers exist; none may be invented.

## Product Principles

1. The yes is sacred: nothing is ordered without it, and it is always clear what it covers.
2. Say why. Every refusal names the rule and offers something safe.
3. Show the work, quietly: tool calls are one tap away, never in the way.
4. Fast to a meal: one question at most.

## Accessibility & Inclusion

WCAG 2.2 AA. Diet and allergy states never rely on colour alone. Works with a keyboard and a screen reader, and respects reduced motion.
