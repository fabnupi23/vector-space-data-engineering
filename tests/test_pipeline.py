from __future__ import annotations

import json
import zipfile
from pathlib import Path

import polars as pl
import pytest

from vsde.hashing import frame_fingerprint, sha256_file
from vsde.lineage.manifest import RunManifest, lineage_graph, new_run_id
from vsde.pipeline.config import PipelineConfig
from vsde.pipeline.run import PipelineError, RunSummary, run_pipeline
from vsde.sources.registry import load_sources

from .conftest import PROJECT


def test_reference_run_succeeds_and_writes_layout(reference_run: RunSummary) -> None:
    assert reference_run.status == "succeeded"
    d = reference_run.run_dir
    for rel in (
        "manifest.json",
        "quality_report.json",
        "bronze/cmapss.parquet",
        "bronze/rul.parquet",
        "quarantine/rows.parquet",
        "silver/cmapss.parquet",
        "silver/conditions.parquet",
        "gold/features.parquet",
        "gold/normalization.parquet",
    ):
        assert (d / rel).is_file(), rel
    assert (
        reference_run.rows["bronze"] == reference_run.rows["silver"] == reference_run.rows["gold"]
    )


def test_manifest_hashes_match_files_on_disk(reference_run: RunSummary) -> None:
    manifest = RunManifest.read(reference_run.run_dir)
    assert [s.stage for s in manifest.stages] == ["ingest", "validate", "silver", "gold"]
    assert manifest.source["verified"] is False  # synthetic archive
    assert len(manifest.config_hash) == 64
    for stage in manifest.stages:
        for ref in stage.outputs:
            path = reference_run.run_dir / ref.path
            assert ref.sha256 == sha256_file(path)
            assert ref.fingerprint == frame_fingerprint(pl.read_parquet(path))
            assert ref.rows == pl.read_parquet(path).height
    gold = next(s for s in manifest.stages if s.stage == "gold")
    assert gold.params["selected_sensors"]
    assert manifest.environment["packages"]["polars"]


def test_lineage_graph_connects_stages(reference_run: RunSummary) -> None:
    graph = lineage_graph(RunManifest.read(reference_run.run_dir))
    edges = {(e["from"], e["to"]) for e in graph["edges"]}
    assert ("stage:ingest", "artifact:bronze") in edges
    assert ("artifact:bronze", "stage:validate") in edges
    assert ("artifact:silver", "stage:gold") in edges
    assert ("stage:gold", "artifact:gold") in edges


def test_rerun_is_bitwise_reproducible(
    reference_run: RunSummary,
    pipeline_config: PipelineConfig,
    synthetic_archive: Path,
    base_dir: Path,
    tmp_path: Path,
) -> None:
    again = run_pipeline(
        pipeline_config,
        archive=synthetic_archive,
        runs_dir=tmp_path,
        source=None,
        base_dir=base_dir,
    )

    def ids(run: Path) -> dict[str, tuple[str | None, str | None]]:
        m = RunManifest.read(run)
        return {r.name: (r.sha256, r.fingerprint) for s in m.stages for r in s.outputs}

    assert ids(again.run_dir) == ids(reference_run.run_dir)


def test_lineage_off_writes_no_manifest(
    pipeline_config: PipelineConfig, synthetic_archive: Path, base_dir: Path, tmp_path: Path
) -> None:
    summary = run_pipeline(
        pipeline_config,
        archive=synthetic_archive,
        runs_dir=tmp_path,
        source=None,
        base_dir=base_dir,
        lineage=False,
    )
    assert summary.status == "succeeded"
    assert not (summary.run_dir / "manifest.json").exists()
    assert (summary.run_dir / "gold/features.parquet").is_file()


def test_bad_rows_are_quarantined(
    pipeline_config: PipelineConfig, synthetic_archive: Path, base_dir: Path, tmp_path: Path
) -> None:
    corrupted = tmp_path / "corrupted.zip"
    with zipfile.ZipFile(synthetic_archive) as src, zipfile.ZipFile(corrupted, "w") as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "train_FD001.txt":
                lines = data.decode().splitlines()
                lines.insert(3, lines[2])  # duplicate a row
                data = ("\n".join(lines) + "\n").encode()
            dst.writestr(item, data)
    summary = run_pipeline(
        pipeline_config,
        archive=corrupted,
        runs_dir=tmp_path / "runs",
        source=None,
        base_dir=base_dir,
    )
    assert summary.rows["quarantined"] == 1
    quarantine = pl.read_parquet(summary.run_dir / "quarantine/rows.parquet")
    assert quarantine.get_column("failed_rules").to_list() == [["unique_key"]]
    assert quarantine.get_column("source_line").to_list() == [4]
    report = json.loads((summary.run_dir / "quality_report.json").read_text())
    assert report["rows_quarantined"] == 1


def test_failed_rul_coverage_marks_run_failed(
    pipeline_config: PipelineConfig, synthetic_archive: Path, base_dir: Path, tmp_path: Path
) -> None:
    broken = tmp_path / "broken.zip"
    with zipfile.ZipFile(synthetic_archive) as src, zipfile.ZipFile(broken, "w") as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "RUL_FD002.txt":
                data = b"\n".join(data.splitlines()[:-1]) + b"\n"
            dst.writestr(item, data)
    summary = run_pipeline(
        pipeline_config, archive=broken, runs_dir=tmp_path / "r", source=None, base_dir=base_dir
    )
    assert summary.status == "failed"
    assert RunManifest.read(summary.run_dir).status == "failed"


def test_errors_are_recorded_in_manifest(
    pipeline_config: PipelineConfig, base_dir: Path, tmp_path: Path
) -> None:
    empty = tmp_path / "empty.zip"
    with zipfile.ZipFile(empty, "w"):
        pass
    with pytest.raises(KeyError):
        run_pipeline(
            pipeline_config,
            archive=empty,
            runs_dir=tmp_path / "r",
            source=None,
            base_dir=base_dir,
            run_id="20260101T000000Z-deadbeef",
        )
    manifest = RunManifest.read(tmp_path / "r" / "20260101T000000Z-deadbeef")
    assert manifest.status == "error"
    assert manifest.error is not None and "KeyError" in manifest.error
    with pytest.raises(PipelineError, match="exists"):
        run_pipeline(
            pipeline_config,
            archive=empty,
            runs_dir=tmp_path / "r",
            source=None,
            base_dir=base_dir,
            run_id="20260101T000000Z-deadbeef",
        )


def test_verified_source_rejects_wrong_archive(
    pipeline_config: PipelineConfig, synthetic_archive: Path, base_dir: Path, tmp_path: Path
) -> None:
    spec = load_sources(PROJECT / "configs" / "sources.yaml")["cmapss"]
    from vsde.sources.download import IntegrityError

    with pytest.raises(IntegrityError):
        run_pipeline(
            pipeline_config,
            archive=synthetic_archive,
            runs_dir=tmp_path,
            source=spec,
            base_dir=base_dir,
        )


def test_run_ids_are_unique_within_a_second(
    pipeline_config: PipelineConfig, synthetic_archive: Path, base_dir: Path, tmp_path: Path
) -> None:
    rid = new_run_id("a" * 64)
    (tmp_path / rid).mkdir()
    (tmp_path / f"{rid}-1").mkdir()
    from datetime import UTC, datetime

    from vsde.lineage import manifest as manifest_mod

    fixed = datetime.strptime(rid[:16], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
    original = manifest_mod.new_run_id
    try:
        import vsde.pipeline.run as run_mod

        run_mod.new_run_id = lambda h, now=None: original("a" * 64, fixed)  # type: ignore[assignment]
        summary = run_pipeline(
            pipeline_config,
            archive=synthetic_archive,
            runs_dir=tmp_path,
            source=None,
            base_dir=base_dir,
            lineage=False,
        )
    finally:
        run_mod.new_run_id = original
    assert summary.run_id == f"{rid}-2"


def test_parquet_row_groups_follow_config_not_chunk_layout(
    reference_run: RunSummary, pipeline_config: PipelineConfig
) -> None:
    """Regression (E5): row-group boundaries must not depend on in-memory chunking."""
    import pyarrow.parquet as pq

    size = pipeline_config.parquet.row_group_size
    meta = pq.ParquetFile(reference_run.run_dir / "gold/features.parquet").metadata
    groups = [meta.row_group(i).num_rows for i in range(meta.num_row_groups)]
    assert all(g == size for g in groups[:-1])
    assert 0 < groups[-1] <= size


def test_writer_is_byte_stable_for_differently_chunked_frames(tmp_path: Path) -> None:
    """Sizes chosen so that a plain ``write_parquet`` (Polars 2.2) yields different row groups
    for the two layouts ([100k]*3 vs [140k, 140k, 20k]); the pipeline writer must not."""
    from vsde.pipeline.config import ParquetConfig
    from vsde.pipeline.run import write_parquet

    n = 300_000
    one = pl.DataFrame({"a": range(n), "b": [float(i) / 3 for i in range(n)]})
    many = pl.concat([one.slice(i, 70_000) for i in range(0, n, 70_000)], rechunk=False)
    assert many.n_chunks() > 1
    shas = []
    for name, frame in (("one", one), ("many", many)):
        path = tmp_path / f"{name}.parquet"
        write_parquet(frame, path, ParquetConfig())
        shas.append(sha256_file(path))
    assert shas[0] == shas[1]


def test_stage_inputs_reuse_output_fingerprints(
    pipeline_config: PipelineConfig,
    synthetic_archive: Path,
    base_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each frame is fingerprinted once: 7 written artifacts + 1 in-memory input."""
    import vsde.pipeline.run as run_mod

    calls: list[int] = []
    real = run_mod.frame_fingerprint

    def counting(frame: pl.DataFrame) -> str:
        calls.append(frame.height)
        return real(frame)

    monkeypatch.setattr(run_mod, "frame_fingerprint", counting)
    summary = run_pipeline(
        pipeline_config,
        archive=synthetic_archive,
        runs_dir=tmp_path,
        source=None,
        base_dir=base_dir,
    )
    assert len(calls) == 8
    manifest = RunManifest.read(summary.run_dir)
    outputs = {r.name: r for s in manifest.stages for r in s.outputs}
    for stage in manifest.stages:
        for ref in stage.inputs:
            if ref.name in outputs:
                assert ref.fingerprint == outputs[ref.name].fingerprint
                assert ref.sha256 == outputs[ref.name].sha256
