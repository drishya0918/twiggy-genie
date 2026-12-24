import pytest
from pydantic import SecretStr, ValidationError

from twiggy_api.config import Settings


def test_production_refuses_dev_secrets() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(app_env="production")
    ok = Settings(
        app_env="production",
        jwt_secret=SecretStr("x" * 48),
        confirm_hmac_secret=SecretStr("y" * 48),
    )
    assert ok.app_env == "production"


@pytest.mark.parametrize("env", ["development", "test", "production"])
def test_cors_accepts_https_and_local_http(env: str) -> None:
    origins = [
        "https://twiggy-genie-topaz-five.vercel.app",
        "http://localhost:3000",
        "http://127.0.0.1",
        "https://example.org:8443",
    ]
    settings = Settings(
        app_env=env,
        jwt_secret=SecretStr("x" * 48),
        confirm_hmac_secret=SecretStr("y" * 48),
        cors_origins=origins,
    )
    assert settings.cors_origins == origins


@pytest.mark.parametrize("env", ["development", "test", "production"])
@pytest.mark.parametrize(
    "origin",
    [
        "*",
        "https://*.example.org",
        "http://example.org",
        "http://localhost.example.org",
        "http://127.0.0.2",
        "http://[::1]",
        "http://localhost:3000/",
        "https://example.org/",
        "https://example.org/path",
        "https://example.org?query",
        "https://example.org#fragment",
        "https://user@example.org",
        "https://example.org:65536",
        "https://",
        "ftp://localhost",
        "example.org",
        "",
    ],
)
def test_cors_rejects_invalid_origin(env: str, origin: str) -> None:
    with pytest.raises(ValidationError, match=r"CORS_ORIGINS\[1\]"):
        Settings(app_env=env, cors_origins=["https://example.org", origin])
