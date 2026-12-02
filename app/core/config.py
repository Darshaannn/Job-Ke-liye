from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central application settings loaded from environment or .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    host: str = "127.0.0.1"
    port: int = 8000

    # Safety & Execution Controls (fail-closed defaults)
    dry_run: bool = True
    discovery_enabled: bool = False
    outbound_kill_switch: bool = True
    synthetic_only: bool = True

    # Database
    database_url: str = (
        "postgresql+psycopg://careerpilot_app:CHANGE_ME@127.0.0.1:5432/careerpilot_dev"
    )
    test_database_url: str = (
        "postgresql+psycopg://careerpilot_app:CHANGE_ME@127.0.0.1:5432/careerpilot_test"
    )

    # Security
    session_secret: str = Field(default="CHANGE_ME_LOCAL_DEV_ONLY", repr=False)
    groq_api_key: str | None = Field(default=None, repr=False)
    tavily_api_key: str | None = Field(default=None, repr=False)
    gmail_client_id: str | None = Field(default=None, repr=False)
    gmail_client_secret: str | None = Field(default=None, repr=False)
    gmail_redirect_uri: str = "http://127.0.0.1:8000/api/v1/oauth/gmail/callback"
    allowed_hosts: str = "127.0.0.1,localhost,testserver"
    allowed_origins: str = "http://127.0.0.1:5173,http://localhost:5173"

    @property
    def allowed_hosts_list(self) -> list[str]:
        return [h.strip().lower() for h in self.allowed_hosts.split(",") if h.strip()]

    @property
    def allowed_origins_list(self) -> list[str]:
        return [o.strip().lower() for o in self.allowed_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
