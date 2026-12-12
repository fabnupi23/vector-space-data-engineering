from __future__ import annotations

import json
import shutil
from pathlib import Path

import polars as pl
import pytest
from typer.testing import CliRunner

from vsde.cli import app
from vsde.lineage.manifest import RunManifest
from vsde.pipeline.config import load_pipeline_config
from vsde.pipeline.run import run_pipeline
from vsde.settings import get_settings
from vsde.sources.registry import load_sources

from .conftest import PROJECT, REAL_ARCHIVE

runner = CliRunner()


@pytest.fixture()
def project_copy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, base_dir: Path) -> Path:
    shutil.copytree(base_dir / "configs", tmp_path / "configs")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VSDE_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setenv("VSDE_DATA_DIR", str(tmp_path / "data"))
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def test_cli_sources_and_demo(project_copy: Path) -> None:
    out = runner.invoke(app, ["sources"])
    assert out.exit_code == 0, out.output
    assert "cmapss" in out.output and "present=False" in out.output
    demo = runner.invoke(app, ["demo"])
    assert demo.exit_code == 0, demo.output
    assert "status=succeeded" in demo.output
    assert (project_copy / "data/synthetic/pipeline.yaml").is_file()


def test_cli_run_with_archive_override(project_copy: Path, synthetic_archive: Path) -> None:
    out = runner.invoke(app, ["run", "--archive", str(synthetic_archive)])
    assert out.exit_code == 0, out.output
    payload = json.loads(out.output[out.output.index("{") :])
    assert payload["status"] == "succeeded"
    assert RunManifest.read(Path(payload["run_dir"])).source["verified"] is False


def test_cli_rejects_unknown_names(project_copy: Path) -> None:
    assert runner.invoke(app, ["download", "nope"]).exit_code != 0
    assert runner.invoke(app, ["experiment", "E99"]).exit_code != 0


def test_cli_experiment_e8(project_copy: Path) -> None:
    shutil.copytree(
        PROJECT / "configs" / "experiments",
        project_copy / "configs" / "experiments",
        dirs_exist_ok=True,
    )
    out = runner.invoke(app, ["experiment", "e8"])
    assert out.exit_code == 0, out.output
    assert "E8" in out.output


@pytest.mark.real_data
@pytest.mark.skipif(not REAL_ARCHIVE.exists(), reason="real C-MAPSS archive not downloaded")
def test_real_archive_end_to_end(tmp_path: Path) -> None:
    cfg = load_pipeline_config(PROJECT / "configs" / "pipeline.yaml")
    spec = load_sources(PROJECT / "configs" / "sources.yaml")["cmapss"]
    summary = run_pipeline(
        cfg, archive=REAL_ARCHIVE, runs_dir=tmp_path, source=spec, base_dir=PROJECT
    )
    assert summary.status == "succeeded"
    assert summary.rows == {"bronze": 265256, "silver": 265256, "gold": 265256, "quarantined": 0}
    report = json.loads((summary.run_dir / "quality_report.json").read_text())
    mismatch = next(r for r in report["table_rules"] if r["rule_id"] == "documented_unit_counts")
    assert {(s["subset"], s["split"], s["observed"]) for s in mismatch["samples"]} == {
        ("FD004", "train", 249),
        ("FD004", "test", 248),
    }
    conditions = pl.read_parquet(summary.run_dir / "silver/conditions.parquet")
    assert conditions.height == 6
