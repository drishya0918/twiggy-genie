"""The rate limiter keys on the client IP, so a caller must not be able to choose it."""

from __future__ import annotations

import re
from pathlib import Path

from starlette.types import Receive, Scope, Send
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

ENTRYPOINT = Path(__file__).resolve().parents[4] / "deploy" / "entrypoint.sh"


async def _client_ip(trusted: str, forwarded: str) -> str:
    seen: list[str] = []

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        seen.append(scope["client"][0])

    async def unused(*_: object) -> dict[str, object]:
        return {}

    scope = {
        "type": "http",
        "scheme": "http",
        "client": ("172.26.14.35", 1234),  # Lightsail's load balancer
        "headers": [(b"x-forwarded-for", forwarded.encode())],
    }
    await ProxyHeadersMiddleware(app, trusted_hosts=trusted)(scope, unused, unused)  # type: ignore[arg-type]
    return seen[0]


async def test_spoofed_forwarded_for_is_ignored() -> None:
    match = re.search(r"--forwarded-allow-ips='([^']+)'", ENTRYPOINT.read_text(encoding="utf-8"))
    assert match is not None
    trusted = match.group(1)
    # The load balancer appends the real address after whatever the caller sent.
    assert await _client_ip(trusted, "1.2.3.4, 203.0.113.9") == "203.0.113.9"
    assert await _client_ip(trusted, "203.0.113.9") == "203.0.113.9"
