"""Basic configuration tests."""

from src.config import Settings


def test_default_settings():
    """Settings load with defaults when no env vars are set."""
    s = Settings(
        _env_file=None,  # type: ignore[call-arg]
    )
    assert s.nats_url == "nats://localhost:4222"
    assert s.database_url.startswith("postgresql://")
    assert s.mock_mode is False


def test_mock_mode():
    """Mock mode can be enabled via settings."""
    s = Settings(
        mock_mode=True,
        _env_file=None,  # type: ignore[call-arg]
    )
    assert s.mock_mode is True
