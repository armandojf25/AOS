"""Application configuration via environment variables.

TODO: add validation for database_url format
"""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """AOS config. All fields overridable via AOS_ env prefix."""

    # Database
    database_url: str = "postgresql://aos:aos_dev_only@localhost:5432/aos"

    # NATS
    nats_url: str = "nats://localhost:4222"

    # LLM Providers
    openai_api_key: str = ""
    anthropic_api_key: str = ""

    # ChromaDB
    chroma_host: str = "localhost"
    chroma_port: int = 8000

    # Application
    log_level: str = "INFO"
    mock_mode: bool = False

    # FIXME: env_file doesn't work inside Docker if .env is not mounted
    model_config = {"env_prefix": "AOS_", "env_file": ".env"}


settings = Settings()
