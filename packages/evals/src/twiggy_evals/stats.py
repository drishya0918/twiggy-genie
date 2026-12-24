"""Honest uncertainty. Forty cases is a small sample, so every rate comes with a range."""

from __future__ import annotations

import random
from collections.abc import Sequence


def bootstrap(
    outcomes: Sequence[bool], *, draws: int = 10_000, seed: int = 7
) -> tuple[float, float]:
    """95% percentile-bootstrap interval for a pass rate. Seeded, so reports are repeatable."""
    n = len(outcomes)
    wins = sum(outcomes)
    if wins in (0, n):
        # Resampling identical outcomes gives a zero-width range, which would be a lie.
        edge = no_more_than(n)
        return (1 - edge, 1.0) if wins else (0.0, edge)
    rng = random.Random(seed)  # noqa: S311 (statistics, not secrets)
    rates = sorted(rng.binomialvariate(n, wins / n) / n for _ in range(draws))
    return rates[round(draws * 0.025)], rates[round(draws * 0.975) - 1]


def no_more_than(n: int, confidence: float = 0.95) -> float:
    """Seeing 0 events in n tries, the highest true rate still consistent with that
    (exact binomial). For 40 tries it is about 7%, not zero."""
    return float(1 - (1 - confidence) ** (1 / n))
