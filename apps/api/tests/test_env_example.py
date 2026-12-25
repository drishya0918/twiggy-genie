from __future__ import annotations

import re
from pathlib import Path

from twiggy_api.config import Settings

EXAMPLE = Path(__file__).resolve().parents[3] / ".env.example"


def test_every_setting_is_in_the_example_file_and_nothing_real_is() -> None:
    text = EXAMPLE.read_text(encoding="utf-8")
    listed = dict(re.findall(r"^(?:# )?([A-Z][A-Z0-9_]+)=(.*)$", text, re.M))
    assert {name.upper() for name in Settings.model_fields} <= set(listed)
    assert listed["LLM_API_KEY"] == ""
    assert {listed["JWT_SECRET"], listed["CONFIRM_HMAC_SECRET"]} == {"change-me"}


def test_the_example_values_are_the_real_defaults() -> None:
    listed = dict(re.findall(r"^([A-Z][A-Z0-9_]+)=(.*)$", EXAMPLE.read_text("utf-8"), re.M))
    defaults = Settings.model_construct()
    for name in ("genie_daily_budget_usd", "genie_user_daily_budget_usd", "rate_limit_per_minute",
                 "rate_limit_burst", "db_pool_size", "confirmation_ttl_seconds"):  # fmt: skip
        assert float(listed[name.upper()]) == float(getattr(defaults, name)), name
