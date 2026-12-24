import pytest
from fastapi import Response
from fastapi.testclient import TestClient
from pydantic import SecretStr
from starlette.types import Message, Receive, Scope, Send

from twiggy_api import main
from twiggy_api.config import Settings
from twiggy_api.ops.headers import SecurityHeadersMiddleware

CSP = "default-src 'none'; frame-ancestors 'none'"


@pytest.mark.parametrize("env", ["development", "test", "production"])
def test_security_headers(monkeypatch: pytest.MonkeyPatch, env: str) -> None:
    settings = Settings(
        app_env=env,
        jwt_secret=SecretStr("x" * 48),
        confirm_hmac_secret=SecretStr("y" * 48),
        cors_origins=["http://localhost:3000"],
    )
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    app = main.create_app()

    @app.get("/broken")
    async def broken() -> None:
        raise RuntimeError

    @app.get("/custom")
    async def custom() -> Response:
        return Response(headers={"Referrer-Policy": "origin", "Content-Security-Policy": "sandbox"})

    client = TestClient(app, raise_server_exceptions=False)
    for path, status in [("/healthz", 200), ("/missing", 404), ("/broken", 500)]:
        response = client.get(path)
        assert response.status_code == status
        headers = response.headers
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert headers["Referrer-Policy"] == "no-referrer"
        assert headers["X-Frame-Options"] == "DENY"
        assert headers["Permissions-Policy"] == "camera=(), geolocation=(), microphone=()"
        assert headers["Cross-Origin-Resource-Policy"] == "cross-origin"
        assert headers["Content-Security-Policy"] == CSP
        expected = "max-age=31536000" if env == "production" else None
        assert headers.get("Strict-Transport-Security") == expected

    for path in ("/docs", "/redoc"):
        response = client.get(path)
        assert response.status_code == 200
        assert "Content-Security-Policy" not in response.headers
        assert response.headers["X-Frame-Options"] == "DENY"

    headers = client.get("/custom").headers
    assert headers["Referrer-Policy"] == "origin"
    assert headers["Content-Security-Policy"] == "sandbox"

    for origin in ("http://localhost:3000", "http://localhost:3001"):
        response = client.options(
            "/mcp", headers={"Origin": origin, "Access-Control-Request-Method": "POST"}
        )
        assert response.headers["Content-Security-Policy"] == CSP
        expected = origin if origin in settings.cors_origins else None
        assert response.headers.get("Access-Control-Allow-Origin") == expected


def test_rate_limit_response_has_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(rate_limit_enabled=True, rate_limit_burst=1, rate_limit_per_minute=1)
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    client = TestClient(main.create_app())
    assert client.get("/missing").status_code == 404
    response = client.get("/mcp")
    assert response.status_code == 429
    assert "Retry-After" in response.headers
    assert response.headers["Content-Security-Policy"] == CSP


async def test_stream_forwards_chunks_before_completion() -> None:
    sent: list[Message] = []

    async def receive() -> Message:
        raise AssertionError

    async def record(message: Message) -> None:
        sent.append(message)

    async def stream(scope: Scope, receive: Receive, send: Send) -> None:
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"data: 1\n\n", "more_body": True})
        assert sent[1]["body"] == b"data: 1\n\n"
        assert sent[1]["more_body"]
        await send({"type": "http.response.body", "body": b""})

    middleware = SecurityHeadersMiddleware(stream, production=False)
    await middleware({"type": "http", "path": "/events"}, receive, record)
    assert len(sent) == 3
