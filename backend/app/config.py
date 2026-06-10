from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Application settings loaded from the project-root .env file."""

    app_env: str = "development"
    demo_mode: bool = False
    agent_mode: Literal["mock", "api"] = "mock"
    allow_live_orders: bool = False
    # When true (and not demo_mode), market source blocks fetch real read-only OHLCV from
    # Binance via ccxt. Set to false (or demo_mode=true) to use deterministic mock candles —
    # e.g. for offline/CI runs. Falls back to mock automatically if a fetch fails.
    live_market_data: bool = True

    project_root: Path = PROJECT_ROOT
    packages_dir: Path = PROJECT_ROOT / "packages"
    private_packages_dir: Path = PROJECT_ROOT / "_private" / "packages"
    templates_dir: Path = PROJECT_ROOT / "templates"
    data_dir: Path = PROJECT_ROOT / "data"

    openai_api_key: str | None = None
    openai_model: str = "gpt-4o"

    gemini_api_key: str | None = None
    gemini_model: str = "gemini-1.5-pro"

    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-sonnet-4-6"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "local-model"

    # CoinMarketCap (read-only macro data): true BTC dominance for the regime read. Optional —
    # when unset the market-packet builder falls back to the relative-strength dominance proxy.
    cmc_api_key: str | None = None

    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), str(PROJECT_ROOT / "backend" / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def db_path(self) -> Path:
        return self.data_dir / "app.db"

    @property
    def workflow_projects_dir(self) -> Path:
        return self.data_dir / "workflow_projects"

    @property
    def credential_store_path(self) -> Path:
        return self.data_dir / "secrets" / "credentials.json"

    @property
    def knowledge_uploads_dir(self) -> Path:
        return self.data_dir / "knowledge_uploads"

    @property
    def artifact_uploads_dir(self) -> Path:
        return self.data_dir / "user_artifacts"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    (settings.data_dir / "logs").mkdir(parents=True, exist_ok=True)
    settings.workflow_projects_dir.mkdir(parents=True, exist_ok=True)
    settings.credential_store_path.parent.mkdir(parents=True, exist_ok=True)
    settings.knowledge_uploads_dir.mkdir(parents=True, exist_ok=True)
    settings.artifact_uploads_dir.mkdir(parents=True, exist_ok=True)
    settings.packages_dir.mkdir(parents=True, exist_ok=True)
    return settings
