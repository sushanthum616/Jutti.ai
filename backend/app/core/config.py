from functools import lru_cache
from pathlib import Path

from pydantic import AnyHttpUrl, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    database_url: str
    openai_api_key: str | None = None

    model_config = SettingsConfigDict(
        env_file=REPOSITORY_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


class CorsSettings(BaseSettings):
    """Browser policy can load without requiring a database connection string."""

    model_config = Settings.model_config
    cors_allowed_origins: list[AnyHttpUrl] = Field(default_factory=list)
    cors_auth_context_enabled: bool = False
    cors_low_stock_enabled: bool = False
    cors_movement_history_enabled: bool = False
    cors_order_reads_enabled: bool = False
    cors_saved_sales_enabled: bool = False
    cors_restaurant_verification_enabled: bool = False

    @field_validator("cors_allowed_origins")
    @classmethod
    def require_explicit_origins(cls, origins: list[AnyHttpUrl]) -> list[AnyHttpUrl]:
        for origin in origins:
            if (
                "*" in (origin.host or "")
                or origin.username is not None
                or origin.password is not None
                or origin.path not in {None, "/"}
                or origin.query is not None
                or origin.fragment is not None
            ):
                raise ValueError("Use explicit HTTP(S) origins without credentials, paths, queries, or fragments")
        return origins


@lru_cache
def get_cors_settings() -> CorsSettings:
    return CorsSettings()
