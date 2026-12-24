import tomllib
from pathlib import Path

import genie
import twiggy_api
import twiggy_evals


def test_every_package_carries_the_release_version() -> None:
    root = Path(__file__).resolve().parents[3]
    release = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    versions = {p.__version__ for p in (twiggy_api, genie, twiggy_evals)}
    assert versions == {release["project"]["version"]}
