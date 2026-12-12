"""Shared fixtures. All tests run on SYNTHETIC data unless marked ``real_data``."""

from __future__ import annotations

import shutil
from pathlib import Path

import polars as pl
import pytest
import yaml

from vsde.pipeline.config import PipelineConfig, load_pipeline_config
from vsde.pipeline.run import RunSummary, run_pipeline
from vsde.quality.contract import Bounds, Contract, load_bounds, load_contract
from vsde.quality.profile import profile_bounds, write_bounds
from vsde.sources import cmapss
from vsde.synthetic import build_archive

PROJECT = Path(__file__).resolve().parents[1]
REAL_ARCHIVE = PROJECT / "data" / "raw" / "cmapss" / "CMAPSSData.zip"


@pytest.fixture(scope="session")
def synthetic_archive(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_archive(tmp_path_factory.mktemp("archive") / "CMAPSSData.synthetic.zip")


@pytest.fixture(scope="session")
def bronze(synthetic_archive: Path) -> pl.DataFrame:
    frame, _, _ = cmapss.read_all(synthetic_archive)
    return frame


@pytest.fixture(scope="session")
def rul(synthetic_archive: Path) -> pl.DataFrame:
    _, frame, _ = cmapss.read_all(synthetic_archive)
    return frame


@pytest.fixture(scope="session")
def base_dir(tmp_path_factory: pytest.TempPathFactory, bronze: pl.DataFrame) -> Path:
    """A project-like directory: real contract + sources, bounds profiled on synthetic data."""
    base = tmp_path_factory.mktemp("project")
    (base / "configs" / "contracts").mkdir(parents=True)
    (base / "configs" / "experiments").mkdir()
    shutil.copy(PROJECT / "configs" / "contracts" / "cmapss.yaml", base / "configs" / "contracts")
    shutil.copy(PROJECT / "configs" / "sources.yaml", base / "configs")
    shutil.copy(PROJECT / "configs" / "pipeline.yaml", base / "configs")
    write_bounds(
        profile_bounds(bronze, margin_fraction=0.10, provenance={"source": "synthetic"}),
        base / "configs" / "contracts" / "cmapss_bounds.yaml",
    )
    return base


@pytest.fixture(scope="session")
def pipeline_config(base_dir: Path) -> PipelineConfig:
    return load_pipeline_config(base_dir / "configs" / "pipeline.yaml")


@pytest.fixture(scope="session")
def contract(base_dir: Path) -> Contract:
    return load_contract(base_dir / "configs" / "contracts" / "cmapss.yaml")


@pytest.fixture(scope="session")
def bounds(base_dir: Path) -> Bounds:
    return load_bounds(base_dir / "configs" / "contracts" / "cmapss_bounds.yaml")


@pytest.fixture(scope="session")
def reference_run(
    pipeline_config: PipelineConfig, synthetic_archive: Path, base_dir: Path
) -> RunSummary:
    return run_pipeline(
        pipeline_config,
        archive=synthetic_archive,
        runs_dir=base_dir / "runs",
        source=None,
        base_dir=base_dir,
    )


def write_yaml(path: Path, payload: object) -> Path:
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    return path
