from __future__ import annotations

from pathlib import Path

import numpy as np
import polars as pl
import pytest

from vsde.bench.engines import ENGINES, to_polars
from vsde.bench.scale import UNIT_OFFSET, scale_tables
from vsde.pipeline.config import ConditionConfig, PipelineConfig
from vsde.pipeline.run import RunSummary
from vsde.pipeline.transform import condition_table, fit_normalization, gold_polars, to_silver

ROUNDING = ConditionConfig(op1=0, op2=2, op3=0)


def test_conditions_are_deterministic_and_discrete(bronze: pl.DataFrame) -> None:
    table = condition_table(bronze, ROUNDING)
    assert table.equals(condition_table(bronze.reverse(), ROUNDING))
    silver, _ = to_silver(bronze, ROUNDING)
    per_subset = silver.group_by("subset").agg(pl.col("condition").n_unique()).sort("subset")
    counts = dict(zip(per_subset["subset"], per_subset["condition"], strict=True))
    assert counts["FD001"] == 1 and counts["FD002"] == 6
    assert silver.get_column("condition").null_count() == 0


def test_silver_is_sorted_by_key(bronze: pl.DataFrame) -> None:
    silver, _ = to_silver(bronze.sample(fraction=1.0, shuffle=True, seed=1), ROUNDING)
    assert silver.equals(silver.sort("subset", "split", "unit", "cycle"))


def test_normalisation_is_fitted_on_train_only(bronze: pl.DataFrame) -> None:
    silver, _ = to_silver(bronze, ROUNDING)
    params = fit_normalization(silver, 1e-4)
    shifted_test = silver.with_columns(
        pl.when(pl.col("split") == "test")
        .then(pl.col("s2") * 10)
        .otherwise(pl.col("s2"))
        .alias("s2")
    )
    assert fit_normalization(shifted_test, 1e-4).table.equals(params.table)
    assert "s1" not in params.sensors  # constant in single-condition subsets
    with pytest.raises(ValueError, match="training"):
        fit_normalization(silver.filter(pl.col("split") == "test"), 1e-4)
    with pytest.raises(ValueError, match="informative"):
        fit_normalization(silver, 1e9)


def test_gold_labels_and_rolling_statistics(bronze: pl.DataFrame, rul: pl.DataFrame) -> None:
    silver, _ = to_silver(bronze, ROUNDING)
    params = fit_normalization(silver, 1e-4)
    gold = gold_polars(silver, params, rul, window=5, rul_cap=20)
    train_unit = gold.filter(
        (pl.col("subset") == "FD001") & (pl.col("split") == "train") & (pl.col("unit") == 1)
    )
    last = train_unit.get_column("cycle").max()
    assert train_unit.get_column("rul").to_list() == [
        last - c for c in train_unit.get_column("cycle")
    ]  # type: ignore[operator]
    assert train_unit.get_column("rul_capped").max() == 20
    test_unit = gold.filter(
        (pl.col("subset") == "FD003") & (pl.col("split") == "test") & (pl.col("unit") == 2)
    )
    true_rul = (
        rul.filter((pl.col("subset") == "FD003") & (pl.col("unit") == 2))
        .get_column("rul_at_last_cycle")
        .item()
    )
    assert test_unit.get_column("rul")[-1] == true_rul
    z = train_unit.get_column(f"z_{params.sensors[0]}").to_numpy()
    mean = train_unit.get_column(f"z_{params.sensors[0]}_mean").to_numpy()
    std = train_unit.get_column(f"z_{params.sensors[0]}_std").to_numpy()
    for i in range(len(z)):
        window = z[max(0, i - 4) : i + 1]
        assert mean[i] == pytest.approx(window.mean())
        if len(window) >= 2:
            assert std[i] == pytest.approx(window.std(ddof=1))
        else:
            assert np.isnan(std[i]) or std[i] is None


def test_engines_are_equivalent(reference_run: RunSummary) -> None:
    run = reference_run.run_dir
    args = (
        run / "silver/cmapss.parquet",
        run / "gold/normalization.parquet",
        run / "bronze/rul.parquet",
        30,
        125,
    )
    ref = to_polars(ENGINES["polars"](*args))
    gold = pl.read_parquet(run / "gold/features.parquet")
    assert ref.equals(gold)
    for engine in ("pandas", "duckdb"):
        other = to_polars(ENGINES[engine](*args))
        assert other.columns == ref.columns, engine
        for col in ref.columns:
            a, b = ref.get_column(col), other.get_column(col)
            if a.dtype.is_float():
                an = a.fill_null(np.nan).to_numpy()
                bn = b.fill_null(np.nan).to_numpy()
                np.testing.assert_allclose(
                    bn, an, rtol=1e-9, atol=1e-12, equal_nan=True, err_msg=f"{engine}:{col}"
                )
            else:
                assert a.cast(pl.String).to_list() == b.cast(pl.String).to_list(), f"{engine}:{col}"


def test_scale_tables(reference_run: RunSummary) -> None:
    silver = pl.read_parquet(reference_run.run_dir / "silver/cmapss.parquet")
    rul = pl.read_parquet(reference_run.run_dir / "bronze/rul.parquet")
    s3, r3 = scale_tables(silver, rul, 3, seed=1)
    assert s3.height == 3 * silver.height and r3.height == 3 * rul.height
    assert s3.slice(0, silver.height).equals(silver)
    replica = s3.slice(silver.height, silver.height)
    assert replica.get_column("unit").min() > UNIT_OFFSET  # type: ignore[operator]
    rel = (replica.get_column("s2") / silver.get_column("s2") - 1).abs().max()
    assert 0 < rel < 1e-3  # type: ignore[operator]
    assert scale_tables(silver, rul, 3, seed=1)[0].equals(s3)
    with pytest.raises(ValueError, match="factor"):
        scale_tables(silver, rul, 0)


def test_pipeline_config_rejects_unknown_subsets(
    pipeline_config: PipelineConfig, tmp_path: Path
) -> None:
    payload = pipeline_config.model_dump()
    payload["subsets"] = ["FD001", "FD009"]
    with pytest.raises(ValueError, match="subsets"):
        PipelineConfig.model_validate(payload)
    payload["subsets"] = ["FD003", "FD001", "FD001"]
    assert PipelineConfig.model_validate(payload).subsets == ["FD001", "FD003"]
