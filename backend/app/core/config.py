from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration, read from environment variables and `backend/.env`.

    Every variable uses the `FLUX_STUDIO_` prefix, e.g. `FLUX_STUDIO_PORT=8000`.
    """

    model_config = SettingsConfigDict(
        env_prefix="FLUX_STUDIO_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Flux Studio"
    environment: Literal["development", "production", "test"] = "development"
    host: str = "127.0.0.1"
    port: int = 8000
    # Only applied in development; the API listens on localhost and is not exposed to the LAN.
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    log_level: Literal["debug", "info", "warning", "error"] = "info"


@lru_cache
def get_settings() -> Settings:
    return Settings()
