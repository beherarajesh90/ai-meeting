from app.checks import livekit_http_url, to_asyncpg_dsn


def test_livekit_ws_url_becomes_http() -> None:
    assert livekit_http_url("ws://localhost:7880") == "http://localhost:7880"


def test_livekit_wss_url_becomes_https() -> None:
    assert livekit_http_url("wss://meet.example.com") == "https://meet.example.com"


def test_sqlalchemy_dsn_loses_its_driver_suffix_for_asyncpg() -> None:
    dsn = "postgresql+asyncpg://quorum:pw@db:5432/quorum"
    assert to_asyncpg_dsn(dsn) == "postgresql://quorum:pw@db:5432/quorum"


def test_plain_postgres_dsn_is_unchanged() -> None:
    assert to_asyncpg_dsn("postgresql://a:b@h/d") == "postgresql://a:b@h/d"
