from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-backed configuration. Secrets are never read from source files."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", case_sensitive=False, extra="ignore"
    )

    bot_token: str
    api_football_key: str
    database_url: str = "postgresql+asyncpg://matchly:matchly@localhost:5432/matchly"
    api_football_base_url: str = "https://v3.football.api-sports.io"
    redis_url: str | None = None
    admin_ids: str = ""
    default_timezone: str = "Asia/Tashkent"
    default_language: str = "en"
    api_timeout_seconds: float = Field(default=15.0, gt=0, le=60)
    api_max_retries: int = Field(default=3, ge=0, le=5)
    cache_live_seconds: int = Field(default=30, ge=15)
    cache_fixture_seconds: int = Field(default=300, ge=30)
    cache_reference_seconds: int = Field(default=86400, ge=300)
    telegram_messages_per_second: int = Field(default=25, ge=1, le=30)
    log_level: str = "INFO"
    environment: str = "production"

    @field_validator("default_language")
    @classmethod
    def supported_language(cls, value: str) -> str:
        if value not in {"en", "uz", "ru"}:
            raise ValueError("DEFAULT_LANGUAGE must be en, uz, or ru")
        return value

    @field_validator("admin_ids")
    @classmethod
    def valid_admin_ids(cls, value: str) -> str:
        for raw_id in value.split(","):
            raw_id = raw_id.strip()
            if raw_id and not raw_id.isdigit():
                raise ValueError("ADMIN_IDS must contain comma-separated numeric Telegram IDs")
        return value

    @property
    def administrator_ids(self) -> set[int]:
        return {int(value.strip()) for value in self.admin_ids.split(",") if value.strip()}


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
