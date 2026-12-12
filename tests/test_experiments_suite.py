"""Experiment code paths on SYNTHETIC data with tiny configurations (smoke tests).

These tests check that every experiment runs end to end and writes a complete result
directory. They are not the experiments: published numbers come only from executions of
``vsde experiment <EID>`` on the real archive.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from vsde.experiments import suite
from vsde.experiments.suite import Paths
from vsde.pipeline.run import RunSummary

from .conftest import PROJECT, REAL_ARCHIVE


@pytest.fixture()
def synthetic_paths(
    reference_run: RunSummary, base_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Paths:
    paths = Paths(base_dir, tmp_path / "raw", tmp_path / "results")
    paths.work = tmp_path / "work"
    monkeypatch.setattr(Paths, "reference", lambda self: reference_run.run_dir)
    return paths


def _complete(root: Path) -> dict[str, object]:
    meta = json.loads((root / "experiment.json").read_text())
    assert meta["status"] == "completed"
    assert (root / "metrics.json").is_file() and (root / "log.txt").is_file()
    assert list((root / "tables").glob("*.csv"))
    return dict(json.loads((root / "metrics.json").read_text()))


def test_e2_smoke(synthetic_paths: Paths) -> None:
    cfg = {"id": "E2", "faults": ["duplicate_row", "offset_drift"], "rates": [0.01], "seeds": [0]}
    metrics = _complete(suite.e2_faults(cfg, synthetic_paths))
    assert metrics["pooled"]["duplicate_row|contract_quarantine"]["recall"] == 1.0  # type: ignore[index]
    assert list((synthetic_paths.results / "E2").glob("*/figures/*.png"))


def test_e3_smoke(synthetic_paths: Paths) -> None:
    cfg = {
        "id": "E3",
        "engines": ["polars", "duckdb"],
        "scale_factors": [1, 2],
        "repeats": 1,
        "warmup": 0,
        "window": 30,
        "rul_cap": 125,
        "seed": 0,
    }
    metrics = _complete(suite.e3_engines(cfg, synthetic_paths))
    assert set(metrics["median_wall_s"]) == {"polars|sf1", "polars|sf2", "duckdb|sf1", "duckdb|sf2"}  # type: ignore[arg-type]


def test_e4_smoke_skips_unconfigured_postgres(
    synthetic_paths: Paths, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("VSDE_POSTGRES_DSN", raising=False)
    cfg = {
        "id": "E4",
        "formats": ["csv", "parquet_zstd", "postgres"],
        "scale_factors": [1],
        "queries": ["q1_aggregate", "q2_unit_lookup"],
        "repeats": 1,
        "warmup": 0,
        "seed": 0,
    }
    metrics = _complete(suite.e4_storage(cfg, synthetic_paths))
    assert metrics["formats_skipped"] == ["postgres"]
    assert set(metrics["bytes"]) == {"csv|sf1", "parquet_zstd|sf1"}  # type: ignore[arg-type]


@pytest.mark.real_data
@pytest.mark.skipif(not REAL_ARCHIVE.exists(), reason="real C-MAPSS archive not downloaded")
def test_e1_and_e5_on_real_archive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(PROJECT)
    paths = Paths(PROJECT, REAL_ARCHIVE.parent.parent, tmp_path / "results")
    paths.work = tmp_path / "work"
    e1 = _complete(suite.e1_profile({"id": "E1"}, paths))
    assert e1["rows_total"] == 265256
    assert e1["operating_conditions_total"] == 6
    e5 = _complete(suite.e5_reproducibility({"id": "E5", "repetitions": 2}, paths))
    assert e5["artifacts_identical_content"] == e5["artifacts"]
