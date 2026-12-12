"""Declarative data contracts (YAML) for tabular time-series data."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from vsde.schema import MEASUREMENT_COLUMNS, SENSOR_COLUMNS, SETTING_COLUMNS

Severity = Literal["error", "warn"]

_ALIASES: dict[str, tuple[str, ...]] = {
    "@measurements": MEASUREMENT_COLUMNS,
    "@sensors": SENSOR_COLUMNS,
    "@settings": SETTING_COLUMNS,
}


def expand_columns(columns: list[str]) -> tuple[str, ...]:
    out: list[str] = []
    for col in columns:
        out.extend(_ALIASES.get(col, (col,)))
    return tuple(dict.fromkeys(out))


class _Rule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    severity: Severity = "error"
    description: str = ""


class NotNullRule(_Rule):
    kind: Literal["not_null"] = "not_null"
    columns: list[str]


class UniqueRule(_Rule):
    kind: Literal["unique"] = "unique"
    columns: list[str]


class SequenceRule(_Rule):
    """Within each group, ``column`` must equal 1, 2, 3, ... in source order."""

    kind: Literal["sequence"] = "sequence"
    column: str
    start: int = 1


class RangeRule(_Rule):
    """Values must lie inside per-subset bounds from a profiled bounds file."""

    kind: Literal["range"] = "range"
    columns: list[str]


class FlatlineRule(_Rule):
    """Flags runs of >= ``min_run`` identical consecutive values (stuck sensor)."""

    kind: Literal["flatline"] = "flatline"
    columns: list[str]
    min_run: int = Field(ge=2)


RowRule = Annotated[
    NotNullRule | UniqueRule | SequenceRule | RangeRule | FlatlineRule,
    Field(discriminator="kind"),
]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    name: str
    version: int = Field(ge=1)
    group_by: list[str]
    order_by: list[str]
    rules: list[RowRule]
    check_documented_unit_counts: bool = True
    check_rul_coverage: bool = True


def load_contract(path: Path) -> Contract:
    return Contract.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


class Bounds(BaseModel):
    """Per-subset [low, high] bounds profiled from the *training* split only."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    method: str
    margin_fraction: float
    profiled_from: dict[str, str]
    bounds: dict[str, dict[str, tuple[float, float]]]


def load_bounds(path: Path) -> Bounds:
    return Bounds.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
