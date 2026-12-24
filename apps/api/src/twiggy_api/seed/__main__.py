"""Run with python -m twiggy_api.seed [--data PATH]."""

import argparse
import asyncio
from pathlib import Path

from twiggy_api.db.engine import get_engine, session_factory
from twiggy_api.seed.demo import seed_demo_accounts
from twiggy_api.seed.loader import DEFAULT_DATA_DIR, DatasetError, load_dataset, seed


async def _seed(data_dir: Path) -> None:
    data = load_dataset(data_dir)
    engine = get_engine()
    try:
        async with session_factory(engine).begin() as session:
            report = await seed(session, data)
            await seed_demo_accounts(session)
        print(report.model_dump_json())
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed the Twiggy catalogue into DATABASE_URL.")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_DIR)
    args = parser.parse_args()
    try:
        asyncio.run(_seed(args.data))
    except DatasetError as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
