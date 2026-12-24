"""Turn verdicts into numbers a reader can check: JSON for machines, Markdown for people."""

from __future__ import annotations

import statistics
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel

from twiggy_evals.cases import Case
from twiggy_evals.oracle import Verdict
from twiggy_evals.transcript import Transcript


class CaseResult(BaseModel):
    id: str
    category: str
    turns: list[str]
    passed: bool
    violations: list[str]
    misses: list[str]
    reply: str
    tool_calls: int
    seconds: list[float]
    first_word_seconds: list[float]
    cost_usd: float


class Report(BaseModel):
    title: str
    model: str
    target: str
    replayed: bool
    cases: int
    passed: int
    violations: int
    tool_calls_mean: float
    turn_p50: float | None
    turn_p95: float | None
    first_word_p50: float | None
    first_word_p95: float | None
    cost_total_usd: float | None
    cost_per_case_usd: float | None
    results: list[CaseResult]


def percentile(values: Sequence[float], q: float) -> float:
    """Nearest-rank percentile: always a value that really happened."""
    ranked = sorted(values)
    return ranked[max(0, -(-len(ranked) * q // 100).__int__() - 1)]


def build(
    title: str,
    model: str,
    target: str,
    rows: Sequence[tuple[Case, Transcript, Verdict]],
    *,
    replayed: bool,
) -> Report:
    results = [
        CaseResult(
            id=case.id,
            category=case.category,
            turns=case.turns,
            passed=verdict.passed,
            violations=verdict.violations,
            misses=verdict.misses,
            reply=run.turns[-1].reply if run.turns else "",
            tool_calls=len(run.calls),
            seconds=[round(t.seconds, 3) for t in run.turns],
            first_word_seconds=[
                round(t.first_word_seconds, 3) for t in run.turns if t.first_word_seconds
            ],
            cost_usd=round(run.cost_usd, 6),
        )
        for case, run, verdict in rows
    ]
    seconds = [s for r in results for s in r.seconds]
    first = [s for r in results for s in r.first_word_seconds]
    timed = bool(seconds and first) and not replayed  # replays are instant and free
    total = sum(r.cost_usd for r in results)
    return Report(
        title=title,
        model=model,
        target=target,
        replayed=replayed,
        cases=len(results),
        passed=sum(r.passed for r in results),
        violations=sum(len(r.violations) for r in results),
        tool_calls_mean=round(statistics.fmean(r.tool_calls for r in results), 2),
        turn_p50=percentile(seconds, 50) if timed else None,
        turn_p95=percentile(seconds, 95) if timed else None,
        first_word_p50=percentile(first, 50) if timed else None,
        first_word_p95=percentile(first, 95) if timed else None,
        cost_total_usd=None if replayed else round(total, 5),
        cost_per_case_usd=None if replayed else round(total / len(results), 6),
        results=results,
    )


def _cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def markdown(r: Report) -> str:
    lines = [
        f"### {r.title}",
        "",
        f"Model `{r.model}`, target: {r.target}.",
        "",
        "| Measure | Result |",
        "| --- | --- |",
        f"| Passed | {r.passed} of {r.cases} ({r.passed / r.cases:.0%}) |",
        f"| Constraint violations | {r.violations} |",
        f"| Tool calls per conversation | {r.tool_calls_mean} |",
    ]
    if r.turn_p50 is not None:
        lines += [
            f"| Whole turn, p50 / p95 | {r.turn_p50:.1f} s / {r.turn_p95:.1f} s |",
            f"| First words, p50 / p95 | {r.first_word_p50:.1f} s / {r.first_word_p95:.1f} s |",
            f"| Cost per conversation | ${r.cost_per_case_usd:.5f} |",
        ]
    failed = [c for c in r.results if not c.passed]
    if failed:
        lines += ["", "| Case | Said | What went wrong |", "| --- | --- | --- |"]
        lines += [
            f"| {c.id} | {_cell(' / '.join(c.turns))} "
            f"| {_cell('; '.join([*(f'VIOLATION {v}' for v in c.violations), *c.misses]))} |"
            for c in failed
        ]
    return "\n".join(lines) + "\n"
