from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import polars as pl
import pytest

from vsde.bench import harness, storage
from vsde.bench.worker import measure
from vsde.experiments.common import ExperimentRun, load_experiment_config
from vsde.experiments.suite import EXPERIMENTS, Paths, e7_out_of_core, e8_ncmapss
from vsde.pipeline.run import RunSummary


@pytest.fixture(scope="module")
def silver_path(reference_run: RunSummary) -> Path:
    return reference_run.run_dir / "silver/cmapss.parquet"


@pytest.mark.parametrize("fmt", storage.FILE_FORMATS)
def test_storage_formats_round_trip_and_queries_agree(
    silver_path: Path, tmp_path: Path, fmt: str
) -> None:
    target = storage.target_path(tmp_path, fmt)
    size = storage.write_format(silver_path, fmt, target)
    assert size == target.stat().st_size > 0
    expected_q1 = storage.run_query("parquet_zstd", silver_path, "q1_aggregate")
    got = storage.run_query(fmt, target, "q1_aggregate")
    assert [r[:3] for r in got] == [r[:3] for r in expected_q1]
    for query in storage.QUERIES:
        assert isinstance(storage.run_query(fmt, target, query), list)


def test_storage_errors(silver_path: Path, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="unknown format"):
        storage.write_format(silver_path, "xls", tmp_path / "x")
    with pytest.raises(RuntimeError, match="VSDE_POSTGRES_DSN"):
        storage.write_format(silver_path, "postgres", tmp_path / "pg")


def test_worker_measures_engine_and_storage(reference_run: RunSummary, tmp_path: Path) -> None:
    d = reference_run.run_dir
    res = measure(
        {
            "kind": "engine",
            "engine": "polars",
            "silver": str(d / "silver/cmapss.parquet"),
            "params": str(d / "gold/normalization.parquet"),
            "rul": str(d / "bronze/rul.parquet"),
            "window": 30,
            "cap": 125,
        }
    )
    assert res["rows"] == reference_run.rows["gold"]
    assert res["wall_s"] > 0 and res["peak_rss_sampled_mb"] >= res["baseline_rss_mb"]
    target = tmp_path / "s.parquet"
    w = measure(
        {
            "kind": "storage_write",
            "format": "parquet_zstd",
            "source": str(d / "silver/cmapss.parquet"),
            "target": str(target),
        }
    )
    assert w["bytes"] == target.stat().st_size
    q = measure(
        {
            "kind": "storage_query",
            "format": "parquet_zstd",
            "target": str(target),
            "query": "q3_filter_single_column",
        }
    )
    assert q["result_rows"] == 1
    with pytest.raises(ValueError, match="unknown case"):
        measure({"kind": "nope"})


def test_worker_pipeline_case_cleans_up(base_dir: Path, synthetic_archive: Path) -> None:
    res = measure(
        {
            "kind": "pipeline",
            "config": str(base_dir / "configs/pipeline.yaml"),
            "sources": str(base_dir / "configs/sources.yaml"),
            "archive": str(synthetic_archive),
            "lineage": True,
            "verify": False,
            "base_dir": str(base_dir),
        }
    )
    assert res["status"] == "succeeded"


def test_harness_subprocess_and_summary(
    reference_run: RunSummary, monkeypatch: pytest.MonkeyPatch
) -> None:
    d = reference_run.run_dir
    case = {
        "kind": "storage_query",
        "format": "parquet_zstd",
        "target": str(d / "silver/cmapss.parquet"),
        "query": "q1_aggregate",
    }
    runs = harness.repeat(case, repeats=2, warmup=1)
    assert [r["repeat"] for r in runs] == [0, 1]
    with pytest.raises(harness.BenchmarkError):
        harness.run_case({"kind": "nope"})
    s = harness.summarise([1.0, 2.0, 3.0, 4.0])
    assert s["median"] == 2.5 and s["iqr"] == 1.5 and s["n"] == 4


def _paths(base: Path, tmp_path: Path) -> Paths:
    return Paths(base, tmp_path / "raw", tmp_path / "results")


def test_experiment_run_lifecycle(tmp_path: Path) -> None:
    run = ExperimentRun.start("E0", "demo", {"x": 1}, tmp_path)
    run.table("t", pl.DataFrame({"a": [1.123456789]}))
    run.metrics = {"m": 1}
    root = run.finish(note="n")
    meta = json.loads((root / "experiment.json").read_text())
    assert meta["status"] == "completed" and meta["config"] == {"x": 1}
    assert meta["hardware"]["logical_cpus"]
    assert (tmp_path / "E0" / "LATEST").read_text().strip() == root.name
    assert (root / "tables" / "t.csv").read_text().splitlines()[1] == "1.123457"


def test_e7_on_tiny_synthetic_file(base_dir: Path, tmp_path: Path) -> None:
    cfg: dict[str, Any] = {
        "id": "E7",
        "rows": 2000,
        "chunk_rows": [500, 2000],
        "repeats": 1,
        "seed": 0,
    }
    root = e7_out_of_core(cfg, _paths(tmp_path, tmp_path))
    metrics = json.loads((root / "metrics.json").read_text())
    assert set(metrics["median_delta_rss_mb"]) == {"500", "2000"}
    assert "SYNTHETIC" in metrics["data"]


def test_e8_reports_not_executed(base_dir: Path, tmp_path: Path) -> None:
    root = e8_ncmapss({"id": "E8"}, _paths(base_dir, tmp_path))
    meta = json.loads((root / "experiment.json").read_text())
    assert meta["status"] == "not_executed"
    assert json.loads((root / "metrics.json").read_text())["status"] == "NOT YET EXECUTED"


def test_experiment_configs_are_valid() -> None:
    from .conftest import PROJECT

    for path in sorted((PROJECT / "configs" / "experiments").glob("*.yaml")):
        cfg = load_experiment_config(path)
        assert cfg["id"] in EXPERIMENTS
        assert path.name.startswith(cfg["id"].lower())
    with pytest.raises(ValueError, match="id"):
        bad = PROJECT / "configs" / "pipeline.yaml"
        load_experiment_config(bad)


def test_power_state_is_recorded_or_none() -> None:
    from vsde.experiments.common import power_state

    state = power_state()
    assert state is None or set(state) == {"on_ac_power", "battery_percent"}


def test_system_load_reports_memory_and_other_processes() -> None:
    from vsde.experiments.common import system_load

    load = system_load(sample_s=0.1)
    assert load["available_memory_gb"] > 0
    assert 0 <= load["cpu_percent_total"] <= 100
    assert len(load["top_other_processes"]) <= 3
    assert all(p["cpu_percent"] > 0 for p in load["top_other_processes"])
