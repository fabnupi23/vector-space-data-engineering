"""Runtime settings loaded from environment variables (prefix ``VSDE_``) or ``.env``."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Process-wide configuration. Paths are resolved relative to the working directory."""

    model_config = SettingsConfigDict(env_prefix="VSDE_", env_file=".env", extra="ignore")

    data_dir: Path = Path("data")
    runs_dir: Path = Path("runs")
    results_dir: Path = Path("experiments/results")
    configs_dir: Path = Path("configs")
    log_level: str = Field(default="INFO", pattern="^(DEBUG|INFO|WARNING|ERROR)$")
    log_json: bool = False
    postgres_dsn: SecretStr | None = None

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
