"""Repo-wide test guard: tests never reach a paid model, whatever is in .env."""

from __future__ import annotations

import os

for _name in ("LLM_API_KEY", "LLM_BASE_URL"):
    os.environ[_name] = ""
