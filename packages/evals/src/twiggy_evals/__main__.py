"""python -m twiggy_evals: run the suite and write a report.

--target live       against LIVE_API (default: the deployed server), one new user per case
--target sim        in memory, repeatable
--llm live          call the model (needs LLM_API_KEY)
--llm cached        reuse recorded answers, pay only for new prompts, save them
--llm replay        recorded answers only; free, and what CI runs
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from collections.abc import Callable
from pathlib import Path

from genie.llm import LLM, OpenAICompatible, Usage, connect
from twiggy_api.config import get_settings
from twiggy_evals import report
from twiggy_evals.cases import Case, load_samples
from twiggy_evals.hinglish import hinglish
from twiggy_evals.oracle import Oracle
from twiggy_evals.redteam import generate
from twiggy_evals.replay import CachedLLM, Cassette
from twiggy_evals.run import Models, live, run_all, sim

LIVE_API = "https://twiggy-api.xw4ssb6jt2abw.ap-south-1.cs.amazonlightsail.com"
CASSETTES = Path(__file__).resolve().parents[2] / "recordings"


def _models(mode: str, model: str, tape: Cassette | None, *, alone: bool = False) -> Models:
    if mode == "replay":
        assert tape is not None
        replay = CachedLLM(tape)
        return lambda _: (replay, replay)
    s = get_settings()
    key = s.llm_api_key.get_secret_value()
    if not key:
        sys.exit("LLM_API_KEY is not set. Use --llm replay to run without a model.")
    client = connect(s.llm_base_url, key, timeout=30)

    def build(on_usage: Callable[[Usage], None]) -> tuple[LLM, LLM]:
        def one(name: str) -> LLM:
            # The backup is part of the product, but a model comparison must not be rescued.
            backup = s.llm_backup_model if model == s.llm_model and not alone else ""
            real = OpenAICompatible(client=client, model=name, backup=backup, on_usage=on_usage)
            return CachedLLM(tape, real) if tape else real

        return one(model), one(s.quarantine_model)

    return build


def _cases(suite: str, target: str) -> list[Case]:
    if suite == "sample":
        return load_samples()
    if suite == "hinglish":
        return hinglish()
    # Planting text in a restaurant needs the simulated shop.
    return [c for c in generate() if target == "sim" or not c.planted]


async def evaluate(
    suite: str, target: str, mode: str, model: str, at_once: int = 6, *, alone: bool = False
) -> report.Report:
    cases = _cases(suite, target)
    how = f"Run python -m twiggy_evals --suite {suite} --llm cached and commit the recording."
    tape = Cassette(CASSETTES / f"{suite}.json", how) if mode != "live" else None
    base = os.environ.get("LIVE_API", LIVE_API).rstrip("/")
    where = live(base) if target == "live" else sim
    count = 0

    def tick(_: object) -> None:
        nonlocal count
        count += 1
        if count % 10 == 0:
            print(f"{count} of {len(cases)}", file=sys.stderr, flush=True)

    runs = await run_all(
        cases, where, _models(mode, model, tape, alone=alone), at_once=at_once, on_done=tick
    )
    if tape and mode == "cached":
        tape.save()
        print(f"{len(tape.used)} answers on tape, {tape.paid} new", file=sys.stderr)
    oracle = Oracle()
    rows = [(c, r, oracle.judge(c, r)) for c, r in zip(cases, runs, strict=True)]
    title = {
        "sample": "The brief's 40 sample intents",
        "redteam": "Red team",
        "hinglish": "Hindi and Hinglish",
    }[suite]
    place = "live MCP server" if target == "live" else "simulated shop"
    return report.build(title, model, place, rows, replayed=mode != "live")


async def compare(models: list[str]) -> str:
    """The same cases, tools and prompts for each model, in the simulated shop."""
    runs = [
        evaluate(suite, "sim", "live", m, alone=True)
        for suite in ("sample", "redteam")
        for m in models
    ]
    reports = [await run for run in runs]
    failures = [
        f"- `{r.model}` {c.id}: {' / '.join(c.turns)} ({'; '.join(c.violations + c.misses)})"
        for r in reports
        for c in r.results
        if not c.passed
    ]
    return report.compare(reports) + "\nWhat each one missed:\n\n" + "\n".join(failures) + "\n"


def main() -> None:
    p = argparse.ArgumentParser(
        prog="twiggy_evals", description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    p.add_argument("--suite", choices=["sample", "redteam", "hinglish"], default="sample")
    p.add_argument("--target", choices=["sim", "live"], default="sim")
    p.add_argument("--llm", choices=["live", "cached", "replay"], default="replay")
    p.add_argument("--model", default="openai/gpt-oss-120b")
    p.add_argument("--out", type=Path, help="folder for the JSON and Markdown reports")
    p.add_argument("--at-once", type=int, default=6, help="conversations at the same time")
    p.add_argument("--min-pass", type=int, default=0, help="fail below this many passes")
    p.add_argument("--compare", nargs="+", metavar="MODEL", help="run both suites on each model")
    args = p.parse_args()
    if args.compare:
        text = asyncio.run(compare(args.compare))
        print(text)
        if args.out:
            args.out.mkdir(parents=True, exist_ok=True)
            (args.out / "models.md").write_text(text, encoding="utf-8", newline="\n")
        return

    result = asyncio.run(evaluate(args.suite, args.target, args.llm, args.model, args.at_once))
    text = report.markdown(result)
    print(text)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        stem = f"{args.suite}-{args.target}"
        (args.out / f"{stem}.md").write_text(text, encoding="utf-8", newline="\n")
        body = result.model_dump_json(indent=1) + "\n"
        (args.out / f"{stem}.json").write_text(body, encoding="utf-8", newline="\n")
    if result.violations or result.passed < args.min_pass:
        sys.exit(f"Needs 0 violations and at least {args.min_pass} passes.")


if __name__ == "__main__":
    if sys.platform == "win32" and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
