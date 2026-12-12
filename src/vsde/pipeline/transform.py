"""Silver and gold transformations (Polars reference implementation).

Silver: validated rows, ordered by (subset, split, unit, cycle), with a discrete operating
``condition`` id derived by rounding the three operational settings.

Gold: per-condition z-score normalisation of informative sensors, trailing rolling mean and
standard deviation per unit, and Remaining-Useful-Life labels.

* Normalisation statistics are fitted on the TRAINING split only and then applied to both
  splits, so no test information leaks into the features.
* A sensor is *informative* when its coefficient of variation (std / |mean|) exceeds
  ``cv_threshold`` in every (subset, condition) cell of the training data.
* RUL (train) = last cycle of the unit - cycle (trajectories run to failure).
  RUL (test)  = ground-truth RUL at the last observed cycle + (last cycle - cycle).
* ``rul_capped`` = min(RUL, cap): the piecewise-linear target used in much of the
  C-MAPSS literature; the cap is configuration, not a claim about engine physics.

The same gold transformation is re-implemented in pandas and DuckDB (``vsde.bench.engines``)
and checked for equivalence in tests; those versions are used for the engine benchmark.
"""

from __future__ import annotations

from dataclasses import dataclass

import polars as pl

from vsde.pipeline.config import ConditionConfig
from vsde.schema import SENSOR_COLUMNS, UNIT_KEY

SILVER_ORDER = ["subset", "split", "unit", "cycle"]


@dataclass(frozen=True, slots=True)
class NormalizationParams:
    sensors: list[str]
    table: pl.DataFrame  # subset, condition, mean_<s>, std_<s> for each selected sensor


def condition_table(frame: pl.DataFrame, rounding: ConditionConfig) -> pl.DataFrame:
    """Deterministic ids for the distinct rounded (op1, op2, op3) tuples, sorted."""
    return (
        frame.select(
            pl.col("op1").round(rounding.op1).alias("op1_r"),
            pl.col("op2").round(rounding.op2).alias("op2_r"),
            pl.col("op3").round(rounding.op3).alias("op3_r"),
        )
        .unique()
        .sort("op1_r", "op2_r", "op3_r")
        .with_row_index("condition")
        .with_columns(pl.col("condition").cast(pl.Int16))
    )


def to_silver(passed: pl.DataFrame, rounding: ConditionConfig) -> tuple[pl.DataFrame, pl.DataFrame]:
    conditions = condition_table(passed, rounding)
    silver = (
        passed.with_columns(
            pl.col("op1").round(rounding.op1).alias("op1_r"),
            pl.col("op2").round(rounding.op2).alias("op2_r"),
            pl.col("op3").round(rounding.op3).alias("op3_r"),
        )
        .join(conditions, on=["op1_r", "op2_r", "op3_r"], how="left")
        .drop("op1_r", "op2_r", "op3_r")
        .sort(SILVER_ORDER)
    )
    return silver, conditions


def fit_normalization(silver: pl.DataFrame, cv_threshold: float) -> NormalizationParams:
    train = silver.filter(pl.col("split") == "train")
    if train.is_empty():
        raise ValueError("cannot fit normalisation without training rows")
    stats = train.group_by("subset", "condition").agg(
        [pl.col(s).mean().alias(f"mean_{s}") for s in SENSOR_COLUMNS]
        + [pl.col(s).std(ddof=1).alias(f"std_{s}") for s in SENSOR_COLUMNS]
    )
    selected: list[str] = []
    for s in SENSOR_COLUMNS:
        cv = (pl.col(f"std_{s}") / pl.col(f"mean_{s}").abs()).fill_nan(0.0).fill_null(0.0)
        if bool(stats.select((cv > cv_threshold).all()).item()):
            selected.append(s)
    if not selected:
        raise ValueError("no informative sensors at this cv_threshold")
    keep = ["subset", "condition"] + [f"{p}_{s}" for s in selected for p in ("mean", "std")]
    return NormalizationParams(selected, stats.select(keep).sort("subset", "condition"))


def gold_polars(
    silver: pl.DataFrame,
    params: NormalizationParams,
    rul: pl.DataFrame,
    *,
    window: int,
    rul_cap: int,
) -> pl.DataFrame:
    sensors = params.sensors
    z = [f"z_{s}" for s in sensors]
    frame = (
        silver.lazy()
        .join(params.table.lazy(), on=["subset", "condition"], how="left")
        .with_columns(
            [
                ((pl.col(s) - pl.col(f"mean_{s}")) / pl.col(f"std_{s}")).alias(f"z_{s}")
                for s in sensors
            ]
        )
        .join(
            rul.lazy().with_columns(pl.lit("test").alias("split")),
            on=["subset", "split", "unit"],
            how="left",
        )
        .with_columns(pl.col("cycle").max().over(UNIT_KEY).alias("__last"))
        .with_columns(
            pl.when(pl.col("split") == "train")
            .then(pl.col("__last") - pl.col("cycle"))
            .otherwise(pl.col("rul_at_last_cycle") + pl.col("__last") - pl.col("cycle"))
            .cast(pl.Int32)
            .alias("rul")
        )
        .sort(SILVER_ORDER)
        .with_columns(
            [
                pl.col(c).rolling_mean(window, min_samples=1).over(UNIT_KEY).alias(f"{c}_mean")
                for c in z
            ]
            + [
                pl.col(c)
                .rolling_std(window, min_samples=2, ddof=1)
                .over(UNIT_KEY)
                .alias(f"{c}_std")
                for c in z
            ]
        )
        .with_columns(pl.min_horizontal("rul", pl.lit(rul_cap)).cast(pl.Int32).alias("rul_capped"))
        .select(
            ["subset", "split", "unit", "cycle", "condition", "rul", "rul_capped"]
            + z
            + [f"{c}_mean" for c in z]
            + [f"{c}_std" for c in z]
        )
    )
    return frame.collect()
