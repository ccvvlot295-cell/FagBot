from __future__ import annotations

import os
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    BOT_TOKEN: str = Field(..., description="Telegram Bot API token")
    ADMIN_IDS: list[int] = Field(default=[7520370397], validate_default=True)
    DATABASE_PATH: str = Field(default="/data/quiz.db", validate_default=True)
    PORT: int = Field(default=8000)
    WEBAPP_URL: str = Field(default="")
    LOG_LEVEL: str = Field(default="INFO")
    SELF_PING_ENABLED: bool = Field(default=True)
    SELF_PING_INTERVAL_SECONDS: int = Field(default=600)

    @field_validator("ADMIN_IDS", mode="before")
    @classmethod
    def parse_admin_ids(cls, v: object) -> list[int]:
        if isinstance(v, str):
            return [int(x.strip()) for x in v.split(",") if x.strip().isdigit()]
        if isinstance(v, list):
            return [int(x) for x in v]
        return []

    @field_validator("DATABASE_PATH", mode="before")
    @classmethod
    def ensure_db_dir(cls, v: str) -> str:
        db_dir = os.path.dirname(v)
        if db_dir:
            try:
                os.makedirs(db_dir, exist_ok=True)
            except OSError:
                # Don't crash settings construction over a directory we
                # can't create (e.g. restricted local environment) — the
                # database layer will surface a clear error on connect.
                pass
        return v

    @property
    def webapp_base_url(self) -> str:
        url = self.WEBAPP_URL.rstrip("/")
        if url.startswith("https://"):
            return url
        return f"https://{url}"


settings = Settings()
