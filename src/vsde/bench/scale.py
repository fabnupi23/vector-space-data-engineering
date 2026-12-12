"""Deterministic scale-up of a real silver table for scalability experiments.

Scale factor ``k`` concatenates ``k`` replicas of the real table. Replica 0 is the
original data; replica ``r > 0`` gets unit ids offset by ``r * UNIT_OFFSET`` and a
multiplicative perturbation ``x * (1 + N(0, 1e-4))`` of every sensor value (seeded), so
that storage encoders cannot exploit exact repetition. The result is *synthetic scaling of
real data*: it preserves schema, cardinalities and value distributions, but it is not new
engine data and must never be used for modelling or reported as such.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import polars as pl

from vsde.schema import SENSOR_COLUMNS

UNIT_OFFSET = 1000
NOISE = 1e-4


def scale_tables(
    silver: pl.DataFrame, rul: pl.DataFrame, factor: int, seed: int = 0
) -> tuple[pl.DataFrame, pl.DataFrame]:
    if factor < 1:
        raise ValueError("factor must be >= 1")
    if silver.get_column("unit").max() >= UNIT_OFFSET:  # type: ignore[operator]
        raise ValueError(f"unit ids must be < {UNIT_OFFSET} to scale")
    silver_parts = [silver]
    rul_parts = [rul]
    for r in range(1, factor):
        rng = np.random.default_rng(seed + r)
        noise = {
            s: pl.Series(
                s, silver.get_column(s).to_numpy() * (1 + rng.normal(0, NOISE, silver.height))
            )
            for s in SENSOR_COLUMNS
        }
        silver_parts.append(
            silver.with_columns((pl.col("unit") + r * UNIT_OFFSET).cast(pl.Int32), *noise.values())
        )
        rul_parts.append(rul.with_columns((pl.col("unit") + r * UNIT_OFFSET).cast(pl.Int32)))
    return pl.concat(silver_parts), pl.concat(rul_parts)


def write_scaled(run_dir: Path, out_dir: Path, factor: int, seed: int = 0) -> tuple[Path, Path]:
    silver_path = out_dir / f"silver_sf{factor}.parquet"
    rul_path = out_dir / f"rul_sf{factor}.parquet"
    if silver_path.exists() and rul_path.exists():
        return silver_path, rul_path
    silver, rul = scale_tables(
        pl.read_parquet(run_dir / "silver/cmapss.parquet"),
        pl.read_parquet(run_dir / "bronze/rul.parquet"),
        factor,
        seed,
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    silver.write_parquet(silver_path, compression="zstd")
    rul.write_parquet(rul_path, compression="zstd")
    return silver_path, rul_path
