from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    app_env: str = "development"
    database_url: str = "postgresql+psycopg://localhost:5432/changeguard"

    allow_signup: bool = True
    session_hours: int = 12

    # One token for the whole server, so private repositories are refused unless
    # this installation is used by a single organization and says so.
    github_token: str | None = None
    github_allow_private: bool = False
    github_webhook_secret: str | None = None

    # GitHub App: all five are needed to switch it on.
    github_app_id: str | None = None
    github_app_slug: str | None = None
    github_app_private_key: str | None = None
    github_app_private_key_path: str | None = None
    github_app_client_id: str | None = None
    github_app_client_secret: str | None = None

    task_queue: str = "inline"  # "inline" or "celery"
    redis_url: str = "redis://127.0.0.1:6379/0"
    otel_exporter: str = "none"  # "none", "console" or "otlp"
    otel_endpoint: str = "http://127.0.0.1:4318"

    llm_provider: str = "none"  # "none" or "ollama"
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:3b"


@lru_cache
def get_settings() -> Settings:
    return Settings()
