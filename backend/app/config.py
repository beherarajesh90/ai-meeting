from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# The dev stack keeps its values in infra/compose/.env. Real environment variables win over it.
ENV_FILE = Path(__file__).resolve().parents[2] / "infra" / "compose" / ".env"


class Settings(BaseSettings):
    """Environment-driven settings. Names match infra/compose/.env.example."""

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    database_url: str = "postgresql+asyncpg://quorum:quorum@127.0.0.1:5433/quorum"
    livekit_url_internal: str = "ws://localhost:7880"
    livekit_url_public: str = "ws://localhost:7880"
    # No defaults for secrets: a missing value fails at startup instead of running
    # with a guessable key. Dev values live in infra/compose/.env.example.
    livekit_api_key: str
    livekit_api_secret: str
    jwt_secret: str
    internal_service_token: str
    # Anything other than "dev" refuses the placeholder secrets from .env.example.
    app_env: str = "production"

    # Token lifetimes from docs/contracts.md section 2.
    access_token_ttl_seconds: int = Field(default=15 * 60, gt=0)
    refresh_token_ttl_days: int = Field(default=30, gt=0)

    # Rate limits (docs/backend-guide.md section 3). The limiter lives in the backend process,
    # so these numbers are per process. The IP limits are generous on purpose: behind Docker
    # Desktop every phone on the LAN can arrive from one address. The email limits are tighter.
    rate_limit_login_per_ip_per_minute: int = Field(default=30, gt=0)
    rate_limit_login_failures_per_email: int = Field(default=5, gt=0)
    rate_limit_login_failure_window_seconds: int = Field(default=15 * 60, gt=0)
    rate_limit_register_per_ip_per_hour: int = Field(default=20, gt=0)
    rate_limit_register_per_email_per_hour: int = Field(default=5, gt=0)

    @model_validator(mode="after")
    def reject_placeholder_secrets(self) -> "Settings":
        if self.app_env == "dev":
            return self
        secrets = {
            "LIVEKIT_API_KEY": self.livekit_api_key,
            "LIVEKIT_API_SECRET": self.livekit_api_secret,
            "JWT_SECRET": self.jwt_secret,
            "INTERNAL_SERVICE_TOKEN": self.internal_service_token,
        }
        bad = [name for name, value in secrets.items() if _is_placeholder(value)]
        if bad:
            raise ValueError(
                f"{', '.join(bad)} still hold development placeholders. "
                "Set real values, or set APP_ENV=dev on a development machine."
            )
        return self


PLACEHOLDER_MARKERS = ("replace-me", "devkey", "devsecret", "changeme")


def _is_placeholder(value: str) -> bool:
    lowered = value.lower()
    return len(value) < 16 or any(marker in lowered for marker in PLACEHOLDER_MARKERS)


@lru_cache
def get_settings() -> Settings:
    return Settings()
