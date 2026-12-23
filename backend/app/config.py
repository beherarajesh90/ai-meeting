from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# The dev stack keeps its values in infra/compose/.env. Real environment variables win over it.
ENV_FILE = Path(__file__).resolve().parents[2] / "infra" / "compose" / ".env"


class Settings(BaseSettings):
    """Environment-driven settings. Names match infra/compose/.env.example."""

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    database_url: str = "postgresql+asyncpg://quorum:quorum@localhost:5433/quorum"
    livekit_url_internal: str = "ws://localhost:7880"
    livekit_url_public: str = "ws://localhost:7880"
    # No defaults for secrets: a missing value fails at startup instead of running
    # with a guessable key. Dev values live in infra/compose/.env.example.
    livekit_api_key: str
    livekit_api_secret: str
    jwt_secret: str
    internal_service_token: str


@lru_cache
def get_settings() -> Settings:
    return Settings()
