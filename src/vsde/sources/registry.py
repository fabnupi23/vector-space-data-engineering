"""Registry of pinned data sources (``configs/sources.yaml``)."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class SourceSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    title: str
    publisher: str
    landing_page: HttpUrl
    url: HttpUrl
    filename: str = Field(pattern=r"^[A-Za-z0-9._-]+$")
    size_bytes: int | None = Field(default=None, gt=0)
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    license: str
    redistribute: bool
    nature: str
    citation: str
    verified_on: str
    status: str | None = None

    @property
    def pinned(self) -> bool:
        return self.sha256 is not None and self.size_bytes is not None

    def local_path(self, raw_dir: Path) -> Path:
        return raw_dir / self.name / self.filename


def load_sources(path: Path) -> dict[str, SourceSpec]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: expected a mapping of source name -> spec")
    return {name: SourceSpec(name=name, **spec) for name, spec in raw.items()}
