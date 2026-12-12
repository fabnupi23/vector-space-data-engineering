"""Pipeline orchestration: ingest -> validate -> silver -> gold, with a manifest per run.

Run layout (``runs/<run_id>/``)::

    manifest.json            provenance of every stage (see vsde.lineage.manifest)
    quality_report.json      contract evaluation
    bronze/cmapss.parquet    typed rows in source order + source_file/source_line
    bronze/rul.parquet       ground-truth RUL of the test units
    quarantine/rows.parquet  rows that failed an error-severity rule (+ failed_rules)
    silver/cmapss.parquet    validated rows with operating condition id
    silver/conditions.parquet
    gold/features.parquet    normalised sensors, rolling statistics, RUL labels
    gold/normalization.parquet

With ``lineage=False`` no hashes, fingerprints or manifest are produced; this mode exists
only so experiment E6 can measure the overhead of lineage tracking.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import polars as pl

from vsde.hashing import config_hash, frame_fingerprint, sha256_file
from vsde.lineage.manifest import (
    ArtifactRef,
    RunManifest,
    StageRecord,
    code_version,
    environment,
    new_run_id,
    write_json,
)
from vsde.pipeline.config import ParquetConfig, PipelineConfig
from vsde.pipeline.transform import fit_normalization, gold_polars, to_silver
from vsde.quality.contract import load_bounds, load_contract
from vsde.quality.validate import validate
from vsde.sources import cmapss
from vsde.sources.download import verify
from vsde.sources.registry import SourceSpec

log = logging.getLogger(__name__)


class PipelineError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class RunSummary:
    run_id: str
    run_dir: Path
    status: str
    rows: dict[str, int]
    duration_s: float


def write_parquet(frame: pl.DataFrame, path: Path, cfg: ParquetConfig) -> None:
    """Write a Parquet file whose bytes depend only on the frame's content and ``cfg``.

    ``rechunk`` plus a fixed ``row_group_size`` make the file layout independent of the
    in-memory chunk layout that parallel operations leave behind (found in E5).
    """
    frame.rechunk().write_parquet(
        path,
        compression=cfg.compression,
        compression_level=cfg.compression_level,
        statistics=True,
        row_group_size=cfg.row_group_size,
    )


@dataclass(slots=True)
class _Ctx:
    run_dir: Path
    lineage: bool
    config: PipelineConfig
    # Output refs by artifact name, with the frame they were computed from. A stage that
    # consumes the same frame object reuses the ref instead of fingerprinting it again
    # (E6 showed that re-fingerprinting inputs roughly doubled the lineage cost).
    _written: dict[str, tuple[pl.DataFrame, ArtifactRef]] = field(default_factory=dict)

    def write(self, frame: pl.DataFrame, rel: str, name: str) -> ArtifactRef:
        path = self.run_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        write_parquet(frame, path, self.config.parquet)
        if not self.lineage:
            return ArtifactRef(name=name, path=rel, rows=frame.height)
        ref = ArtifactRef(
            name=name,
            path=rel,
            sha256=sha256_file(path),
            fingerprint=frame_fingerprint(frame),
            rows=frame.height,
            bytes=path.stat().st_size,
        )
        self._written[name] = (frame, ref)
        return ref

    def ref(self, frame: pl.DataFrame, name: str, rel: str) -> ArtifactRef:
        if not self.lineage:
            return ArtifactRef(name=name, path=rel, rows=frame.height)
        known = self._written.get(name)
        if known is not None and known[0] is frame:
            return known[1]
        return ArtifactRef(
            name=name, path=rel, fingerprint=frame_fingerprint(frame), rows=frame.height
        )


def _stage(
    name: str,
    fn: Callable[[], tuple[list[ArtifactRef], list[ArtifactRef], dict[str, Any], dict[str, Any]]],
) -> StageRecord:
    started = datetime.now(UTC)
    t0 = time.perf_counter()
    inputs, outputs, params, metrics = fn()
    duration = time.perf_counter() - t0
    log.info("stage finished", extra={"stage": name, "duration_s": round(duration, 3)})
    return StageRecord(
        stage=name,
        started_at=started,
        finished_at=datetime.now(UTC),
        duration_s=duration,
        inputs=inputs,
        outputs=outputs,
        params=params,
        metrics=metrics,
    )


def run_pipeline(
    config: PipelineConfig,
    *,
    archive: Path,
    runs_dir: Path,
    source: SourceSpec | None,
    lineage: bool = True,
    run_id: str | None = None,
    base_dir: Path | None = None,
) -> RunSummary:
    """Execute the pipeline on ``archive``.

    ``source`` is the pinned spec the archive must match; pass ``None`` only for synthetic
    test archives, which are then recorded in the manifest as ``verified: false``.
    """
    base = base_dir or Path.cwd()
    contract = load_contract(base / config.contract)
    bounds = load_bounds(base / config.bounds)
    cfg_payload = config.model_dump(mode="json")
    cfg_hash = config_hash(cfg_payload)
    if run_id is None:
        base_id = new_run_id(cfg_hash)
        run_id, n = base_id, 0
        while (runs_dir / run_id).exists():
            n += 1
            run_id = f"{base_id}-{n}"
    run_dir = runs_dir / run_id
    if run_dir.exists():
        raise PipelineError(f"run directory already exists: {run_dir}")
    run_dir.mkdir(parents=True)
    ctx = _Ctx(run_dir=run_dir, lineage=lineage, config=config)

    source_info: dict[str, Any] = {"archive": archive.name, "verified": False}
    if source is not None:
        source_info.update(
            name=source.name,
            url=str(source.url),
            license=source.license,
            sha256=verify(archive, source),
            verified=True,
        )
    elif lineage:
        source_info["sha256"] = sha256_file(archive)

    manifest = RunManifest(
        run_id=run_id,
        pipeline=config.name,
        created_at=datetime.now(UTC),
        config=cfg_payload,
        config_hash=cfg_hash,
        code=code_version(base),
        environment=environment(),
        source=source_info,
        lineage_enabled=lineage,
    )
    t_start = time.perf_counter()
    state: dict[str, Any] = {}
    archive_ref = ArtifactRef(
        name="source_archive", path=archive.name, sha256=source_info.get("sha256")
    )

    def ingest() -> tuple[list[ArtifactRef], list[ArtifactRef], dict[str, Any], dict[str, Any]]:
        bronze, rul, stats = cmapss.read_all(archive, tuple(config.subsets))
        state["bronze"], state["rul"] = bronze, rul
        issues = [i for s in stats for i in s.issues]
        metrics = {
            "rows": bronze.height,
            "lines": sum(s.lines for s in stats),
            "trailing_whitespace_lines": sum(s.trailing_whitespace_lines for s in stats),
            "blank_lines": sum(s.blank_lines for s in stats),
            "parse_issues": len(issues),
            "parse_issue_samples": [asdict(i) for i in issues[:10]],
        }
        outs = [
            ctx.write(bronze, "bronze/cmapss.parquet", "bronze"),
            ctx.write(rul, "bronze/rul.parquet", "rul"),
        ]
        return [archive_ref], outs, {"subsets": config.subsets}, metrics

    def validate_stage() -> tuple[
        list[ArtifactRef], list[ArtifactRef], dict[str, Any], dict[str, Any]
    ]:
        result = validate(state["bronze"], contract, bounds, state["rul"])
        passed, quarantined = result.split()
        report = result.report()
        state["passed"], state["report"] = passed, report
        write_json(run_dir / "quality_report.json", report)
        outs = [ctx.write(quarantined, "quarantine/rows.parquet", "quarantine")]
        ins = [ctx.ref(state["bronze"], "bronze", "bronze/cmapss.parquet")]
        params = {
            "contract": contract.name,
            "contract_version": contract.version,
            "bounds_profiled_from": bounds.profiled_from,
        }
        metrics = {k: report[k] for k in ("rows_in", "rows_passed", "rows_quarantined", "status")}
        return ins, outs, params, metrics

    def silver_stage() -> tuple[
        list[ArtifactRef], list[ArtifactRef], dict[str, Any], dict[str, Any]
    ]:
        silver, conditions = to_silver(state["passed"], config.conditions)
        state["silver"] = silver
        outs = [
            ctx.write(silver, "silver/cmapss.parquet", "silver"),
            ctx.write(conditions, "silver/conditions.parquet", "conditions"),
        ]
        ins = [ctx.ref(state["passed"], "validated_rows", "(in-memory)")]
        return ins, outs, config.conditions.model_dump(), {"conditions": conditions.height}

    def gold_stage() -> tuple[list[ArtifactRef], list[ArtifactRef], dict[str, Any], dict[str, Any]]:
        params = fit_normalization(state["silver"], config.features.cv_threshold)
        gold = gold_polars(
            state["silver"],
            params,
            state["rul"],
            window=config.features.window,
            rul_cap=config.features.rul_cap,
        )
        state["gold"] = gold
        outs = [
            ctx.write(gold, "gold/features.parquet", "gold"),
            ctx.write(params.table, "gold/normalization.parquet", "normalization"),
        ]
        ins = [
            ctx.ref(state["silver"], "silver", "silver/cmapss.parquet"),
            ctx.ref(state["rul"], "rul", "bronze/rul.parquet"),
        ]
        p = {**config.features.model_dump(), "selected_sensors": params.sensors}
        return ins, outs, p, {"rows": gold.height, "feature_columns": gold.width - 7}

    try:
        for name, fn in (
            ("ingest", ingest),
            ("validate", validate_stage),
            ("silver", silver_stage),
            ("gold", gold_stage),
        ):
            manifest.stages.append(_stage(name, fn))
        report = state["report"]
        manifest.status = "failed" if report["status"] == "failed" else "succeeded"
    except Exception as exc:
        manifest.status = "error"
        manifest.error = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        manifest.finished_at = datetime.now(UTC)
        if lineage or manifest.status == "error":
            manifest.write(run_dir)

    rows: dict[str, int] = {k: state[k].height for k in ("bronze", "silver", "gold") if k in state}
    rows["quarantined"] = state["report"]["rows_quarantined"]
    return RunSummary(run_id, run_dir, manifest.status, rows, time.perf_counter() - t_start)
