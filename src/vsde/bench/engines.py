"""The gold transformation in three engines, for experiment E3.

``polars`` is the pipeline's own implementation (``vsde.pipeline.transform.gold_polars``).
``pandas`` and ``duckdb`` re-implement exactly the same semantics:

* left join of per-(subset, condition) normalisation parameters, z = (x - mean) / std;
* RUL label (train: last - cycle; test: rul_at_last + last - cycle), capped copy;
* trailing rolling mean (min 1 sample) and sample std (min 2 samples, ddof=1) over the
  last ``window`` rows of each (subset, split, unit) ordered by cycle.

Equivalence of the three outputs is asserted in ``tests/test_engines.py`` (rtol 1e-9),
so the benchmark compares implementations of one specification, not three different jobs.
Each function takes Parquet paths and returns an in-memory table, so the measured work
includes reading the input - the same for every engine.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
import polars as pl

from vsde.pipeline.transform import NormalizationParams, gold_polars

KEYS = ["subset", "split", "unit"]
ORDER = ["subset", "split", "unit", "cycle"]


def _sensors(columns: list[str]) -> list[str]:
    return [c.removeprefix("mean_") for c in columns if c.startswith("mean_")]


def run_polars(silver: Path, params: Path, rul: Path, window: int, cap: int) -> Any:
    table = pl.read_parquet(params)
    norm = NormalizationParams(_sensors(table.columns), table)
    return gold_polars(
        pl.read_parquet(silver), norm, pl.read_parquet(rul), window=window, rul_cap=cap
    )


def run_pandas(silver: Path, params: Path, rul: Path, window: int, cap: int) -> Any:
    df = pd.read_parquet(silver)
    prm = pd.read_parquet(params)
    rl = pd.read_parquet(rul).assign(split="test")
    sensors = _sensors(list(prm.columns))
    df = df.merge(prm, on=["subset", "condition"], how="left")
    df = df.merge(rl, on=["subset", "split", "unit"], how="left")
    z_cols = []
    for s in sensors:
        df[f"z_{s}"] = (df[s] - df[f"mean_{s}"]) / df[f"std_{s}"]
        z_cols.append(f"z_{s}")
    df = df.sort_values(ORDER, kind="stable").reset_index(drop=True)
    last = df.groupby(KEYS, sort=False)["cycle"].transform("max")
    rul_train = last - df["cycle"]
    rul_test = df["rul_at_last_cycle"] + last - df["cycle"]
    df["rul"] = rul_train.where(df["split"] == "train", rul_test).astype("int32")
    grouped = df.groupby(KEYS, sort=False)[z_cols]
    means = grouped.rolling(window, min_periods=1).mean().reset_index(level=[0, 1, 2], drop=True)
    stds = (
        grouped.rolling(window, min_periods=2).std(ddof=1).reset_index(level=[0, 1, 2], drop=True)
    )
    for c in z_cols:
        df[f"{c}_mean"] = means[c]
        df[f"{c}_std"] = stds[c]
    df["rul_capped"] = df["rul"].clip(upper=cap).astype("int32")
    cols = (
        ["subset", "split", "unit", "cycle", "condition", "rul", "rul_capped"]
        + z_cols
        + [f"{c}_mean" for c in z_cols]
        + [f"{c}_std" for c in z_cols]
    )
    return df[cols]


_IDENT = re.compile(r"^[a-z][a-z0-9_]*$")


def _literal(path: str) -> str:
    return "'" + path.replace("'", "''") + "'"


def gold_sql(silver: str, params: str, rul: str, sensors: list[str], window: int, cap: int) -> str:
    """Build the DuckDB query. Sensor names are validated identifiers, paths are quoted
    literals and window/cap are integers, so no untrusted text reaches the SQL."""
    if not all(_IDENT.match(s) for s in sensors):
        raise ValueError(f"invalid sensor identifiers: {sensors}")
    window, cap = int(window), int(cap)
    silver, params, rul = _literal(silver), _literal(params), _literal(rul)
    z = ", ".join(f"(s.{x} - p.mean_{x}) / p.std_{x} AS z_{x}" for x in sensors)
    w = (
        "(PARTITION BY subset, split, unit ORDER BY cycle "
        f"ROWS BETWEEN {window - 1} PRECEDING AND CURRENT ROW)"
    )
    rolling = (
        ", ".join(f"avg(z_{x}) OVER {w} AS z_{x}_mean" for x in sensors)
        + ", "
        + ", ".join(
            f"CASE WHEN count(z_{x}) OVER {w} >= 2 "
            f"THEN stddev_samp(z_{x}) OVER {w} END AS z_{x}_std"
            for x in sensors
        )
    )
    zs = ", ".join(f"z_{x}" for x in sensors)
    return f"""
    WITH base AS (
        SELECT s.subset, s.split, s.unit, s.cycle, s.condition, {z},
               r.rul_at_last_cycle,
               max(s.cycle) OVER (PARTITION BY s.subset, s.split, s.unit) AS last_cycle
        FROM read_parquet({silver}) s
        LEFT JOIN read_parquet({params}) p USING (subset, condition)
        LEFT JOIN (SELECT *, 'test' AS split FROM read_parquet({rul})) r
               ON r.subset = s.subset AND r.split = s.split AND r.unit = s.unit
    ), labelled AS (
        SELECT *, CAST(CASE WHEN split = 'train' THEN last_cycle - cycle
                            ELSE rul_at_last_cycle + last_cycle - cycle END AS INTEGER) AS rul
        FROM base
    )
    SELECT subset, split, unit, cycle, condition, rul,
           CAST(least(rul, {cap}) AS INTEGER) AS rul_capped, {zs}, {rolling}
    FROM labelled
    ORDER BY subset, split, unit, cycle
    """


def run_duckdb(silver: Path, params: Path, rul: Path, window: int, cap: int) -> Any:
    sensors = _sensors(list(pl.read_parquet_schema(params)))
    sql = gold_sql(silver.as_posix(), params.as_posix(), rul.as_posix(), sensors, window, cap)
    with duckdb.connect() as con:
        return con.sql(sql).to_arrow_table()


ENGINES: dict[str, Callable[[Path, Path, Path, int, int], Any]] = {
    "polars": run_polars,
    "pandas": run_pandas,
    "duckdb": run_duckdb,
}


def to_polars(result: Any) -> pl.DataFrame:
    if isinstance(result, pl.DataFrame):
        return result
    if isinstance(result, pd.DataFrame):
        return pl.from_pandas(result)
    out = pl.from_arrow(result)
    assert isinstance(out, pl.DataFrame)
    return out
