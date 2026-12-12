from __future__ import annotations

from pathlib import Path

import polars as pl
import pytest

from vsde.quality.contract import Bounds, Contract, expand_columns, load_bounds
from vsde.quality.profile import describe, profile_bounds, write_bounds
from vsde.quality.validate import FAIL_PREFIX, SchemaError, validate
from vsde.schema import MEASUREMENT_COLUMNS


def _rows(frame: pl.DataFrame, rule: str, contract: Contract, bounds: Bounds) -> list[int]:
    result = validate(frame, contract, bounds)
    return result.flagged.filter(pl.col(f"{FAIL_PREFIX}{rule}")).get_column("__row__").to_list()


def test_clean_synthetic_data_passes_every_row_rule(
    bronze: pl.DataFrame, contract: Contract, bounds: Bounds
) -> None:
    result = validate(bronze, contract, bounds)
    assert all(o.passed for o in result.rule_outcomes), [o.as_dict() for o in result.rule_outcomes]
    passed, quarantined = result.split()
    assert passed.height == bronze.height and quarantined.height == 0
    assert passed.columns == bronze.columns


def test_not_null_flags_null_and_nan(
    bronze: pl.DataFrame, contract: Contract, bounds: Bounds
) -> None:
    frame = bronze.with_columns(
        pl.when(pl.int_range(pl.len()) == 3).then(None).otherwise(pl.col("s4")).alias("s4"),
        pl.when(pl.int_range(pl.len()) == 7)
        .then(float("nan"))
        .otherwise(pl.col("op2"))
        .alias("op2"),
    )
    assert _rows(frame, "not_null", contract, bounds) == [3, 7]


def test_duplicate_flags_only_the_copy_and_does_not_cascade(
    bronze: pl.DataFrame, contract: Contract, bounds: Bounds
) -> None:
    frame = pl.concat([bronze.head(5), bronze.slice(4, 1), bronze.slice(5)])
    assert _rows(frame, "unique_key", contract, bounds) == [5]
    assert _rows(frame, "cycle_sequence", contract, bounds) == []


def test_sequence_flags_exactly_the_swapped_pair(
    bronze: pl.DataFrame, contract: Contract, bounds: Bounds
) -> None:
    cycles = bronze.get_column("cycle").to_list()
    cycles[10], cycles[11] = cycles[11], cycles[10]
    frame = bronze.with_columns(pl.Series("cycle", cycles, dtype=pl.Int32))
    assert _rows(frame, "cycle_sequence", contract, bounds) == [10, 11]


def test_range_uses_per_subset_bounds(
    bronze: pl.DataFrame, contract: Contract, bounds: Bounds
) -> None:
    high = bounds.bounds["FD001"]["s7"][1]
    frame = bronze.with_columns(
        pl.when(pl.int_range(pl.len()) == 2).then(high + 1).otherwise(pl.col("s7")).alias("s7")
    )
    assert _rows(frame, "value_range", contract, bounds) == [2]


def test_range_rule_requires_bounds(bronze: pl.DataFrame, contract: Contract) -> None:
    with pytest.raises(ValueError, match="bounds"):
        validate(bronze, contract, None)


def test_flatline_detects_runs_at_threshold(
    bronze: pl.DataFrame, contract: Contract, bounds: Bounds
) -> None:
    unit_rows = (
        bronze.with_row_index("i")
        .filter(
            (pl.col("subset") == "FD001") & (pl.col("split") == "train") & (pl.col("unit") == 1)
        )
        .get_column("i")
        .to_list()
    )
    frozen = unit_rows[3:11]  # 8 rows
    value = bronze.get_column("s9")[frozen[0]]
    frame = bronze.with_columns(
        pl.when(pl.int_range(pl.len()).is_in(frozen))
        .then(value)
        .otherwise(pl.col("s9"))
        .alias("s9")
    )
    assert _rows(frame, "flatline", contract, bounds) == frozen
    shorter = bronze.with_columns(
        pl.when(pl.int_range(pl.len()).is_in(frozen[:7]))
        .then(value)
        .otherwise(pl.col("s9"))
        .alias("s9")
    )
    assert _rows(shorter, "flatline", contract, bounds) == []


def test_warn_rules_are_reported_not_quarantined(
    bronze: pl.DataFrame, contract: Contract, bounds: Bounds
) -> None:
    frozen = list(range(0, 9))
    value = bronze.get_column("s9")[0]
    frame = bronze.with_columns(
        pl.when(pl.int_range(pl.len()).is_in(frozen))
        .then(value)
        .otherwise(pl.col("s9"))
        .alias("s9")
    )
    result = validate(frame, contract, bounds)
    _, quarantined = result.split()
    assert quarantined.height == 0
    assert result.status == "passed_with_findings"


def test_quarantine_lists_failed_rules(
    bronze: pl.DataFrame, contract: Contract, bounds: Bounds
) -> None:
    frame = bronze.with_columns(
        pl.when(pl.int_range(pl.len()) == 0).then(None).otherwise(pl.col("s2")).alias("s2")
    )
    _, quarantined = validate(frame, contract, bounds).split()
    assert quarantined.height == 1
    assert quarantined.get_column("failed_rules").to_list() == [["not_null"]]


def test_schema_errors_are_explicit(
    bronze: pl.DataFrame, contract: Contract, bounds: Bounds
) -> None:
    with pytest.raises(SchemaError, match="missing columns"):
        validate(bronze.drop("s3"), contract, bounds)
    with pytest.raises(SchemaError, match="type mismatch"):
        validate(bronze.with_columns(pl.col("s3").cast(pl.String)), contract, bounds)
    with pytest.raises(SchemaError, match="unexpected"):
        validate(bronze.with_columns(pl.lit(1).alias("extra")), contract, bounds)


def test_table_rules_documented_counts_and_rul_coverage(
    bronze: pl.DataFrame, rul: pl.DataFrame, contract: Contract, bounds: Bounds
) -> None:
    result = validate(bronze, contract, bounds, rul)
    outcomes = {o.rule_id: o for o in result.table_outcomes}
    # The synthetic archive has 4/3 units, not the readme's 100/260/...: 8 mismatches.
    assert outcomes["documented_unit_counts"].failed_rows == 8
    assert outcomes["documented_unit_counts"].severity == "warn"
    assert outcomes["rul_coverage"].passed
    broken = validate(bronze, contract, bounds, rul.filter(pl.col("unit") != 1))
    rul_outcome = next(o for o in broken.table_outcomes if o.rule_id == "rul_coverage")
    assert rul_outcome.failed_rows == 4
    assert broken.status == "failed"
    assert broken.report()["status"] == "failed"


def test_expand_columns_aliases() -> None:
    assert expand_columns(["@measurements"]) == MEASUREMENT_COLUMNS
    assert expand_columns(["s1", "@settings", "s1"]) == ("s1", "op1", "op2", "op3")


def test_profile_bounds_round_trip_and_validation(bronze: pl.DataFrame, tmp_path: Path) -> None:
    bounds = profile_bounds(bronze, margin_fraction=0.0, provenance={"x": "y"})
    path = tmp_path / "b.yaml"
    write_bounds(bounds, path)
    loaded = load_bounds(path)
    assert loaded.bounds["FD002"]["s2"][0] < loaded.bounds["FD002"]["s2"][1]
    train = bronze.filter((pl.col("split") == "train") & (pl.col("subset") == "FD002"))
    assert loaded.bounds["FD002"]["s2"][0] <= train.get_column("s2").min()  # type: ignore[operator]
    with pytest.raises(ValueError, match="margin"):
        profile_bounds(bronze, margin_fraction=-1, provenance={})
    with pytest.raises(ValueError, match="training"):
        profile_bounds(bronze.filter(pl.col("split") == "test"), margin_fraction=0.1, provenance={})


def test_describe_reports_constant_sensors_and_conditions(bronze: pl.DataFrame) -> None:
    groups = {(g["subset"], g["split"]): g for g in describe(bronze)["groups"]}
    assert groups[("FD001", "train")]["operating_conditions_rounded"] == 1
    assert groups[("FD002", "train")]["operating_conditions_rounded"] > 1
    assert "s1" in groups[("FD001", "train")]["constant_sensors"]
    assert groups[("FD002", "train")]["constant_sensors"] == []
