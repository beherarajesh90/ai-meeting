from app.config import ENV_FILE, Settings


def test_env_file_points_at_the_compose_folder() -> None:
    assert ENV_FILE.parts[-3:] == ("infra", "compose", ".env")


def test_database_default_matches_the_compose_host_port() -> None:
    settings = Settings(
        _env_file=None,
        livekit_api_key="k",
        livekit_api_secret="s",
        jwt_secret="j",
        internal_service_token="t",
    )
    assert settings.database_url.endswith("localhost:5433/quorum")
