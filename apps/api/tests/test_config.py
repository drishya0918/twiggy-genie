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
