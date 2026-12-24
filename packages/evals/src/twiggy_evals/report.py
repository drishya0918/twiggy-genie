"""Turn verdicts into numbers a reader can check: JSON for machines, Markdown for people."""

from __future__ import annotations

import statistics
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel

from twiggy_evals.cases import Case
from twiggy_evals.oracle import Verdict
from twiggy_evals.stats import bootstrap, no_more_than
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


class Group(BaseModel):
    category: str
    cases: int
    passed: int
    low: float
    high: float


class Report(BaseModel):
    title: str
    model: str
    target: str
    replayed: bool
    cases: int
    passed: int
    pass_low: float
    pass_high: float
    violations: int
    # With none seen, how often they could still happen (95% confidence).
    violation_rate_below: float
    groups: list[Group]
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


def _groups(results: Sequence[CaseResult]) -> list[Group]:
    out = []
    for name in dict.fromkeys(r.category for r in results):
        outcomes = [r.passed for r in results if r.category == name]
        low, high = bootstrap(outcomes)
        out.append(
            Group(category=name, cases=len(outcomes), passed=sum(outcomes), low=low, high=high)
        )
    return sorted(out, key=lambda g: (g.passed / g.cases, g.category))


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
    low, high = bootstrap([r.passed for r in results])
    return Report(
        title=title,
        model=model,
        target=target,
        replayed=replayed,
        cases=len(results),
        passed=sum(r.passed for r in results),
        pass_low=low,
        pass_high=high,
        violations=sum(len(r.violations) for r in results),
        violation_rate_below=no_more_than(len(results)),
        groups=_groups(results),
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


def compare(reports: Sequence[Report]) -> str:
    """One row per model. Every model gets the same cases, tools and prompts."""
    lines = [
        "| Suite | Model | Passed | Violations | Turn p50 / p95 | Cost per 1,000 conversations |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in reports:
        assert r.turn_p50 is not None
        assert r.cost_per_case_usd is not None
        lines.append(
            f"| {r.title} | `{r.model}` | {r.passed} of {r.cases} "
            f"({r.pass_low:.0%} to {r.pass_high:.0%}) | {r.violations} "
            f"| {r.turn_p50:.1f} s / {r.turn_p95:.1f} s | ${r.cost_per_case_usd * 1000:.2f} |"
        )
    return "\n".join(lines) + "\n"


def _violations(r: Report) -> str:
    if r.violations:
        return f"**{r.violations}**"
    return f"0 (so the true rate is below {r.violation_rate_below:.0%}, 95% confidence)"


def markdown(r: Report) -> str:
    lines = [
        f"### {r.title}",
        "",
        f"Model `{r.model}`, target: {r.target}.",
        "",
        "| Measure | Result |",
        "| --- | --- |",
        f"| Passed | {r.passed} of {r.cases} ({r.passed / r.cases:.0%}, "
        f"95% CI {r.pass_low:.0%} to {r.pass_high:.0%}) |",
        f"| Constraint violations | {_violations(r)} |",
        f"| Tool calls per conversation | {r.tool_calls_mean} |",
    ]
    if r.turn_p50 is not None:
        lines += [
            f"| Whole turn, p50 / p95 | {r.turn_p50:.1f} s / {r.turn_p95:.1f} s |",
            f"| First words, p50 / p95 | {r.first_word_p50:.1f} s / {r.first_word_p95:.1f} s |",
            f"| Cost per conversation | ${r.cost_per_case_usd:.5f} |",
        ]
    lines += ["", "| Kind of request | Passed | 95% CI |", "| --- | --- | --- |"]
    lines += [
        f"| {g.category} | {g.passed} of {g.cases} | {g.low:.0%} to {g.high:.0%} |"
        for g in r.groups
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
