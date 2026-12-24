"""Record the replayed conversations with the real model. Needs LLM_API_KEY in .env.

Usage: python scripts/record_conversations.py   (then review the diff and commit it)
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "agent" / "tests"))

from conversations import SCRIPTS, cassette, play

from genie.llm import OpenAICompatible, Usage, connect
from twiggy_api.config import get_settings
from twiggy_evals.replay import CachedLLM


async def main() -> None:
    s = get_settings()
    usage: list[Usage] = []
    client = connect(s.llm_base_url, s.llm_api_key.get_secret_value(), timeout=30)
    tape = cassette()
    live = OpenAICompatible(client=client, model=s.llm_model, on_usage=usage.append)
    llm = CachedLLM(tape, live)
    for name, script in SCRIPTS.items():
        played = await play(script, llm)
        print(f"\n{name}")
        for i, said in enumerate(script.says):
            print(f"  > {said}\n    {played.text(i)}")
    tape.save()
    print(f"\n{len(tape.used)} answers, {tape.paid} new, ${sum(u.cost_usd for u in usage):.4f}")


if __name__ == "__main__":
    asyncio.run(main())
