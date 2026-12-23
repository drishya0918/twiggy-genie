"""Record the replayed conversations with the real model. Needs LLM_API_KEY in .env.

Usage: python scripts/record_conversations.py   (then review the diff and commit it)
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "agent" / "tests"))

from conversations import SCRIPTS, play
from replay import FILE, Recorder

from genie.llm import OpenAICompatible, Usage, connect
from twiggy_api.config import get_settings


async def main() -> None:
    s = get_settings()
    usage: list[Usage] = []
    client = connect(s.llm_base_url, s.llm_api_key.get_secret_value(), timeout=30)
    recorder = Recorder(OpenAICompatible(client=client, model=s.llm_model, on_usage=usage.append))
    for name, script in SCRIPTS.items():
        played = await play(script, recorder)
        print(f"\n{name}")
        for i, said in enumerate(script.says):
            print(f"  > {said}\n    {played.text(i)}")
    FILE.parent.mkdir(exist_ok=True)
    text = json.dumps(recorder.answers, ensure_ascii=False, indent=1, sort_keys=True)
    FILE.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(f"\n{len(recorder.answers)} answers saved, ${sum(u.cost_usd for u in usage):.4f}")


if __name__ == "__main__":
    asyncio.run(main())
