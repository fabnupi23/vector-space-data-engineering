"""Pipeline configuration (YAML), kept separate from code and hashed into every manifest."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

from vsde.schema import SUBSETS


class ConditionConfig(BaseModel):
    """Decimal places used to round op settings into discrete operating conditions."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    op1: int = Field(ge=0, le=6)
    op2: int = Field(ge=0, le=6)
    op3: int = Field(ge=0, le=6)


class FeatureConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    window: int = Field(ge=2, le=500)
    rul_cap: int = Field(ge=1)
    cv_threshold: float = Field(gt=0)


class ParquetConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    compression: Literal["zstd", "snappy", "lz4", "gzip", "uncompressed"] = "zstd"
    compression_level: int | None = 3
    # Fixed row-group size: without it, row-group boundaries follow the in-memory chunk
    # layout left by parallel operations and the file bytes change between runs (E5).
    row_group_size: int = Field(default=65_536, gt=0)


class PipelineConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    name: str
    source: str
    subsets: list[str]
    contract: Path
    bounds: Path
    conditions: ConditionConfig
    features: FeatureConfig
    parquet: ParquetConfig = ParquetConfig()

    @field_validator("subsets")
    @classmethod
    def _known_subsets(cls, value: list[str]) -> list[str]:
        unknown = sorted(set(value) - set(SUBSETS))
        if unknown or not value:
            raise ValueError(f"subsets must be a non-empty subset of {SUBSETS}; got {unknown}")
        return sorted(set(value), key=SUBSETS.index)


def load_pipeline_config(path: Path) -> PipelineConfig:
    return PipelineConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
