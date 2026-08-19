"""
Central configuration. Reads from environment / .env file.
Never hard-code secrets here.
"""
import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-sonnet-4-6"

    DUCKDB_PATH: str = str(PROJECT_ROOT / "data" / "aide.duckdb")
    DOCUMENTS_DIR: str = str(PROJECT_ROOT / "data" / "documents")

    APP_ENV: str = "local"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # SQL safety
    MAX_ROWS_RETURNED: int = 1000
    QUERY_TIMEOUT_SECONDS: int = 30

    @property
    def cors_origin_list(self):
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def anthropic_configured(self) -> bool:
        return bool(self.ANTHROPIC_API_KEY.strip())


settings = Settings()
