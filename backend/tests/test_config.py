from typing import Any

import pytest
from pydantic import ValidationError

from app.config import ENV_FILE, Settings

ENV_EXAMPLE = ENV_FILE.with_name(".env.example")


def test_env_file_points_at_the_compose_folder() -> None:
    assert ENV_FILE.parts[-3:] == ("infra", "compose", ".env")


def test_database_default_matches_the_compose_host_port() -> None:
    settings = Settings(
        _env_file=None,
        livekit_api_key="k",
        livekit_api_secret="s",
        jwt_secret="j",
        internal_service_token="t",
        app_env="dev",
    )
    assert settings.database_url.endswith("localhost:5433/quorum")


GOOD: dict[str, Any] = {
    "livekit_api_key": "lk_live_0f3a9c2d7b1e4a65",
    "livekit_api_secret": "s3cr3t-0f3a9c2d7b1e4a65-8d2c",
    "jwt_secret": "j-0f3a9c2d7b1e4a65-8d2c91",
    "internal_service_token": "t-0f3a9c2d7b1e4a65-8d2c91",
}


def test_real_looking_secrets_are_accepted_outside_dev() -> None:
    assert Settings(_env_file=None, **GOOD).app_env == "production"


def test_placeholder_secrets_are_rejected_outside_dev() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(_env_file=None, **{**GOOD, "jwt_secret": "dev-only-replace-me-0123456789abcdef"})


def test_the_livekit_dev_pair_is_rejected_outside_dev() -> None:
    with pytest.raises(ValidationError, match="LIVEKIT_API_KEY"):
        Settings(_env_file=None, **{**GOOD, "livekit_api_key": "devkey"})


def test_placeholders_are_allowed_when_app_env_is_dev() -> None:
    settings = Settings(
        _env_file=None, app_env="dev", **{**GOOD, "jwt_secret": "dev-only-replace-me-0123"}
    )
    assert settings.app_env == "dev"


def test_env_example_loads_in_dev_mode_and_fails_without_it() -> None:
    values = dict(
        line.split("=", 1)
        for line in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    )
    fields: dict[str, Any] = {key.lower(): value for key, value in values.items()}
    assert Settings(_env_file=None, **fields).app_env == "dev"
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{**fields, "app_env": "production"})
