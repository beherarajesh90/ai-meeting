from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven settings. Names match infra/compose/.env.example."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://quorum:quorum@localhost:5432/quorum"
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
