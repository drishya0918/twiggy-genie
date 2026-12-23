# Design

The look was pinned by the owner's reference image on 23 Dec 2026: dark charcoal, big round plates, a graceful serif headline, glossy red pills. Tokens live in `apps/web/app/globals.css`.

**The food is the light source.** Rooms are charcoal falling to black, and the plate you're about to order is the brightest thing on screen.

## Color

| Token | Value | Job |
| --- | --- | --- |
| night, room, card, raised | `#0b0b0c` `#161617` `#1f1f21` `#2a2a2d` | Surfaces, darkest to nearest |
| cloud, haze | `#f6f4f2` `#b6b3b1` | Text and secondary text |
| chilli, ember, coal | `#dc1420` `#ff2a34` `#8e0b14` | The red pill. Only for actions that move an order forward |
| rose | `#ff7a80` | Red text: readable on dark, where chilli isn't |
| leaf | `#86d07a` | Safe, done, reached |
| turmeric | `#ffb938` | Refusals, allergies and warnings. Never red, so a warning can't look like a button |

Leaf and turmeric always come with an icon and words.

## Type

Philosopher Bold for headlines and restaurant names. Poppins 400, 500 and 600 for everything else, including all money (Philosopher has no ₹). Tabular figures for prices and times.

## Components

- **Plate:** a dish photo cut to a circle with a dark rim. It rises out of the top of its card by about half its height. The card needs `flow-root`, or the margin collapses.
- **Pill buttons:** `btn-red` for the one forward action on a screen, `btn-quiet` for the rest, at least 44px tall.
- **Cards:** 2rem corners, a raised-to-room gradient, a soft shadow with an offset. Cards never nest.
- **Money and verdicts** come from server events, never from Genie's prose.

## Motion

One entrance, `rise` (420ms, ease-settle), for things that arrive during a conversation. Timeline segments fill as stages are reached. Reduced motion turns all of it off.

## Photos

Unsplash, credited in `apps/web/lib/photo-credits.json` and at `/credits`, labelled as serving suggestions. A test fails if a dish in the dataset has no photo.
