"""Application settings loaded from environment variables / .env."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration.

    Every value can be overridden with an environment variable of the same
    name (case-insensitive) or through a local ``.env`` file.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "ADA Corporation Pvt. Ltd. - Cafe Ordering"
    app_version: str = "1.0.0"
    database_url: str = "sqlite:///./cafe.db"
    # Comma separated list, e.g. "http://localhost:3000,https://example.com".
    cors_origins: str = "*"
    # Seed the demo menu on startup when the database is empty.
    auto_seed: bool = True

    # Staff board protection. Empty means auth is disabled (local demo only).
    staff_pin: str = ""
    secret_key: str = "dev-secret-change-me"
    # Public base used in QR codes, e.g. "http://192.168.1.5:8000".
    # Empty means "detect the LAN IP automatically".
    public_base_url: str = ""
    staff_session_hours: int = 12
    table_session_hours: int = 8

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
