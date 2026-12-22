"""The transaction must be committed before the client sees the response."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, MutableMapping
from typing import Any

from twiggy_api.db.engine import get_session
from twiggy_api.main import create_app


class FakeSession:
    async def scalar(self, _: object) -> None:
        return None


async def test_commit_happens_before_the_response_is_sent() -> None:
    log: list[str] = []

    async def session() -> AsyncIterator[FakeSession]:
        yield FakeSession()
        log.append("commit")

    async def receive() -> dict[str, Any]:
        body = json.dumps({"refresh_token": "rt_not_a_real_token"}).encode()
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message: MutableMapping[str, Any]) -> None:
        log.append(message["type"])

    app = create_app()
    app.dependency_overrides[get_session] = session
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/auth/logout",
        "raw_path": b"/api/auth/logout",
        "root_path": "",
        "query_string": b"",
        "headers": [(b"content-type", b"application/json")],
        "client": ("127.0.0.1", 1),
        "server": ("test", 80),
    }
    await app(scope, receive, send)
    assert log[:2] == ["commit", "http.response.start"]
