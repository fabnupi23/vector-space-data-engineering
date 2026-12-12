"""Experiments E1-E8. Protocols: scientific_publication/03_methodology/experimental_protocol.md.

E1  Data quality profile of the real C-MAPSS archive.
E2  Fault-injection detection: contract vs ad hoc cleaning.
E3  Engine comparison (pandas / Polars / DuckDB) across scale factors.
E4  Storage formats: size, write time, query time.
E5  Reproducibility: repeated runs -> identical byte hashes and logical fingerprints.
E6  Overhead of lineage tracking.
E7  Out-of-core HDF5 converter: peak memory vs chunk size (SYNTHETIC HDF5 file).
E8  N-CMAPSS ingestion on the real files (blocked while the source is unavailable).
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

from vsde.bench.harness import repeat, run_case, summarise
from vsde.bench.scale import write_scaled
from vsde.bench.storage import ALL_FORMATS, FILE_FORMATS, QUERIES, postgres_size, target_path
from vsde.experiments.common import ExperimentRun, reference_run
from vsde.faults.evaluate import evaluate_injection
from vsde.faults.inject import inject
from vsde.lineage.manifest import RunManifest
from vsde.quality.contract import load_bounds, load_contract
from vsde.quality.profile import describe
from vsde.sources.cmapss import read_all
from vsde.sources.download import verify
from vsde.sources.registry import load_sources

log = logging.getLogger(__name__)


class Paths:
    def __init__(self, base: Path, raw_dir: Path, results_dir: Path) -> None:
        self.base = base
        self.raw = raw_dir
        self.results = results_dir
        self.work = base / "experiments" / "work"
        self.pipeline = base / "configs" / "pipeline.yaml"
        self.sources = base / "configs" / "sources.yaml"
        self.contract = base / "configs" / "contracts" / "cmapss.yaml"
        self.bounds = base / "configs" / "contracts" / "cmapss_bounds.yaml"

    def reference(self) -> Path:
        return reference_run(self.work, self.raw, self.pipeline, self.sources)


def _plot(run: ExperimentRun, name: str, draw: Callable[[Any], None]) -> None:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:  # pragma: no cover - figures are optional
        log.warning("matplotlib not installed; skipping figure %s", name)
        return
    fig, ax = plt.subplots(figsize=(7, 4.2), dpi=150)
    draw(ax)
    fig.tight_layout()
    fig.savefig(run.figures / f"{name}.png")
    plt.close(fig)


# --------------------------------------------------------------------------- E1
def e1_profile(cfg: dict[str, Any], paths: Paths) -> Path:
    run = ExperimentRun.start("E1", "Data quality profile of C-MAPSS", cfg, paths.results)
    spec = load_sources(paths.sources)["cmapss"]
    archive = spec.local_path(paths.raw)
    digest = verify(archive, spec)
    bronze, rul, stats = read_all(archive)
    prof = describe(bronze)
    groups = pl.DataFrame(
        [
            {
                **g,
                "constant_sensors": ",".join(g["constant_sensors"]),
                "settings_distinct": json.dumps(g["settings_distinct"]),
            }
            for g in prof["groups"]
        ]
    )
    run.table("profile_by_subset_split", groups)
    parse = pl.DataFrame(
        [
            {
                "file": s.source_file,
                "lines": s.lines,
                "rows": s.rows,
                "trailing_whitespace_lines": s.trailing_whitespace_lines,
                "blank_lines": s.blank_lines,
                "issues": len(s.issues),
            }
            for s in stats
        ]
    )
    run.table("parse_stats", parse)
    reference = paths.reference()
    report = json.loads((reference / "quality_report.json").read_text(encoding="utf-8"))
    rules = pl.DataFrame(
        [
            {
                "rule_id": r["rule_id"],
                "kind": r["kind"],
                "severity": r["severity"],
                "failed_rows": r["failed_rows"],
                "samples": json.dumps(r["samples"]),
            }
            for r in [*report["row_rules"], *report["table_rules"]]
        ]
    )
    run.table("contract_outcomes_real_data", rules)
    manifest = RunManifest.read(reference)
    gold = next(s for s in manifest.stages if s.stage == "gold")
    run.metrics = {
        "archive_sha256": digest,
        "rows_total": bronze.height,
        "rul_rows": rul.height,
        "lines_with_trailing_whitespace": sum(s.trailing_whitespace_lines for s in stats),
        "parse_issues": sum(len(s.issues) for s in stats),
        "null_values": int(groups.get_column("null_values").sum()),
        "duplicate_keys": int(groups.get_column("duplicate_keys").sum()),
        "rows_quarantined_real_data": report["rows_quarantined"],
        "documented_unit_count_mismatches": next(
            r["samples"] for r in report["table_rules"] if r["rule_id"] == "documented_unit_counts"
        ),
        "operating_conditions_total": next(
            s.metrics["conditions"] for s in manifest.stages if s.stage == "silver"
        ),
        "selected_sensors": gold.params["selected_sensors"],
        "reference_run": reference.name,
    }
    return run.finish()


# --------------------------------------------------------------------------- E2
def e2_faults(cfg: dict[str, Any], paths: Paths) -> Path:
    run = ExperimentRun.start("E2", "Fault-injection detection", cfg, paths.results)
    reference = paths.reference()
    bronze = pl.read_parquet(reference / "bronze" / "cmapss.parquet")
    contract, bounds = load_contract(paths.contract), load_bounds(paths.bounds)
    rows: list[dict[str, Any]] = []
    for fault in cfg["faults"]:
        for rate in cfg["rates"]:
            for seed in cfg["seeds"]:
                injection = inject(bronze, fault, rate, seed)
                for d in evaluate_injection(injection, contract, bounds):
                    rows.append(
                        {
                            "fault": fault,
                            "rate": rate,
                            "seed": seed,
                            "detector": d.detector,
                            "corrupted": len(injection.corrupted),
                            "tp": d.tp,
                            "fp": d.fp,
                            "fn": d.fn,
                            "precision": d.precision,
                            "recall": d.recall,
                            "f1": d.f1,
                        }
                    )
                log.info("fault evaluated", extra={"fault": fault, "rate": rate, "seed": seed})
    detail = pl.DataFrame(rows)
    run.table("detections_per_seed", detail)
    summary = (
        detail.group_by("fault", "detector", maintain_order=True)
        .agg(
            pl.col("tp").sum(),
            pl.col("fp").sum(),
            pl.col("fn").sum(),
            pl.col("recall").median().alias("recall_median"),
            pl.col("recall").min().alias("recall_min"),
            pl.col("precision").fill_nan(None).median().alias("precision_median"),
        )
        .with_columns(
            (pl.col("tp") / (pl.col("tp") + pl.col("fp"))).alias("precision_pooled"),
            (pl.col("tp") / (pl.col("tp") + pl.col("fn"))).alias("recall_pooled"),
        )
    )
    run.table("detections_summary", summary)
    run.metrics = {
        "pooled": {
            f"{r['fault']}|{r['detector']}": {
                "precision": r["precision_pooled"],
                "recall": r["recall_pooled"],
                "tp": r["tp"],
                "fp": r["fp"],
                "fn": r["fn"],
            }
            for r in summary.to_dicts()
        },
        "trials": len(cfg["faults"]) * len(cfg["rates"]) * len(cfg["seeds"]),
    }

    def draw(ax: Any) -> None:
        faults = list(dict.fromkeys(summary.get_column("fault").to_list()))
        detectors = ["adhoc_baseline", "contract_quarantine", "contract_all"]
        width = 0.27
        x = np.arange(len(faults))
        for i, det in enumerate(detectors):
            vals = [
                summary.filter((pl.col("fault") == f) & (pl.col("detector") == det))
                .get_column("recall_pooled")
                .item()
                for f in faults
            ]
            ax.bar(x + (i - 1) * width, vals, width, label=det)
        ax.set_xticks(x, faults, rotation=30, ha="right")
        ax.set_ylabel("pooled recall")
        ax.set_ylim(0, 1.05)
        ax.set_title("E2 - recall per injected fault type")
        ax.legend(fontsize=8)

    _plot(run, "e2_recall_by_fault", draw)
    return run.finish()


# --------------------------------------------------------------------------- E3
def e3_engines(cfg: dict[str, Any], paths: Paths) -> Path:
    run = ExperimentRun.start("E3", "Engine comparison across scale factors", cfg, paths.results)
    reference = paths.reference()
    params = reference / "gold" / "normalization.parquet"
    rows: list[dict[str, Any]] = []
    for sf in cfg["scale_factors"]:
        silver, rul = write_scaled(reference, paths.work / "scaled", sf, seed=cfg["seed"])
        n_rows = pl.scan_parquet(silver).select(pl.len()).collect().item()
        for engine in cfg["engines"]:
            case = {
                "kind": "engine",
                "engine": engine,
                "silver": str(silver),
                "params": str(params),
                "rul": str(rul),
                "window": cfg["window"],
                "cap": cfg["rul_cap"],
                "label": f"{engine}-sf{sf}",
            }
            for res in repeat(case, repeats=cfg["repeats"], warmup=cfg["warmup"]):
                rows.append({"engine": engine, "scale_factor": sf, "input_rows": n_rows, **res})
    detail = pl.DataFrame(rows)
    run.table("engine_runs", detail)
    summary = _summary(
        detail,
        ["engine", "scale_factor", "input_rows"],
        ["wall_s", "delta_rss_mb", "peak_rss_sampled_mb"],
    )
    run.table("engine_summary", summary)
    run.metrics = {
        "median_wall_s": {
            f"{r['engine']}|sf{r['scale_factor']}": r["wall_s_median"] for r in summary.to_dicts()
        },
        "median_delta_rss_mb": {
            f"{r['engine']}|sf{r['scale_factor']}": r["delta_rss_mb_median"]
            for r in summary.to_dicts()
        },
    }
    for metric, label in (
        ("wall_s", "median wall time (s)"),
        ("delta_rss_mb", "median peak RSS increment (MB)"),
    ):

        def draw(ax: Any, metric: str = metric, label: str = label) -> None:
            for engine in cfg["engines"]:
                part = summary.filter(pl.col("engine") == engine).sort("input_rows")
                ax.plot(part["input_rows"], part[f"{metric}_median"], marker="o", label=engine)
            ax.set_xscale("log")
            ax.set_yscale("log")
            ax.set_xlabel("input rows (log)")
            ax.set_ylabel(label)
            ax.set_title(f"E3 - gold transformation: {label}")
            ax.legend()

        _plot(run, f"e3_{metric}", draw)
    return run.finish()


def _summary(detail: pl.DataFrame, keys: list[str], metrics: list[str]) -> pl.DataFrame:
    out = []
    for key_vals, part in detail.group_by(keys, maintain_order=True):
        row = dict(zip(keys, key_vals, strict=True))
        for m in metrics:
            s = summarise(part.get_column(m).to_list())
            row.update({f"{m}_median": s["median"], f"{m}_iqr": s["iqr"], f"{m}_n": s["n"]})
        out.append(row)
    return pl.DataFrame(out)


# --------------------------------------------------------------------------- E4
def e4_storage(cfg: dict[str, Any], paths: Paths) -> Path:
    run = ExperimentRun.start(
        "E4", "Storage formats: size, write and query time", cfg, paths.results
    )
    reference = paths.reference()
    dsn = os.environ.get("VSDE_POSTGRES_DSN")
    formats = [f for f in cfg["formats"] if f in FILE_FORMATS or (f == "postgres" and dsn)]
    skipped = sorted(set(cfg["formats"]) - set(formats))
    writes: list[dict[str, Any]] = []
    queries: list[dict[str, Any]] = []
    for sf in cfg["scale_factors"]:
        silver, _ = write_scaled(reference, paths.work / "scaled", sf, seed=cfg["seed"])
        n_rows = pl.scan_parquet(silver).select(pl.len()).collect().item()
        out_dir = paths.work / "storage" / f"sf{sf}"
        out_dir.mkdir(parents=True, exist_ok=True)
        for fmt in formats:
            target = target_path(out_dir, fmt) if fmt != "postgres" else out_dir / "pg"
            case = {
                "kind": "storage_write",
                "format": fmt,
                "source": str(silver),
                "target": str(target),
                "dsn": dsn,
                "label": f"write-{fmt}-sf{sf}",
            }
            for res in repeat(case, repeats=cfg["repeats"], warmup=0):
                if fmt == "postgres":
                    res["bytes"] = postgres_size(dsn)
                writes.append({"format": fmt, "scale_factor": sf, "rows": n_rows, **res})
            for q in cfg["queries"]:
                qcase = {
                    "kind": "storage_query",
                    "format": fmt,
                    "target": str(target),
                    "query": q,
                    "dsn": dsn,
                    "label": f"{q}-{fmt}-sf{sf}",
                }
                for res in repeat(qcase, repeats=cfg["repeats"], warmup=cfg["warmup"]):
                    queries.append(
                        {"format": fmt, "scale_factor": sf, "rows": n_rows, "query": q, **res}
                    )
    wdf, qdf = pl.DataFrame(writes), pl.DataFrame(queries)
    run.table("write_runs", wdf.drop("dsn", strict=False))
    run.table("query_runs", qdf)
    wsum = _summary(wdf, ["format", "scale_factor", "rows"], ["wall_s", "bytes", "delta_rss_mb"])
    qsum = _summary(qdf, ["format", "scale_factor", "rows", "query"], ["wall_s", "delta_rss_mb"])
    run.table("write_summary", wsum)
    run.table("query_summary", qsum)
    run.metrics = {
        "formats_measured": formats,
        "formats_skipped": skipped,
        "bytes": {
            f"{r['format']}|sf{r['scale_factor']}": r["bytes_median"] for r in wsum.to_dicts()
        },
        "write_s": {
            f"{r['format']}|sf{r['scale_factor']}": r["wall_s_median"] for r in wsum.to_dicts()
        },
        "query_s": {
            f"{r['query']}|{r['format']}|sf{r['scale_factor']}": r["wall_s_median"]
            for r in qsum.to_dicts()
        },
    }
    biggest = max(cfg["scale_factors"])

    def draw(ax: Any) -> None:
        part = qsum.filter(pl.col("scale_factor") == biggest)
        qs = [q for q in QUERIES if q in cfg["queries"]]
        width = 0.8 / max(1, len(formats))
        x = np.arange(len(qs))
        for i, fmt in enumerate(formats):
            vals = [
                part.filter((pl.col("format") == fmt) & (pl.col("query") == q))
                .get_column("wall_s_median")
                .item()
                for q in qs
            ]
            ax.bar(x + i * width - 0.4 + width / 2, vals, width, label=fmt)
        ax.set_xticks(x, qs)
        ax.set_yscale("log")
        ax.set_ylabel("median query time (s, log)")
        ax.set_title(f"E4 - query time by format (scale factor {biggest})")
        ax.legend(fontsize=8)

    _plot(run, "e4_query_time", draw)
    return run.finish(note=f"skipped formats (not configured): {skipped}" if skipped else None)


# --------------------------------------------------------------------------- E5
def _artifact_ids(run_dir: Path) -> dict[str, dict[str, Any]]:
    manifest = RunManifest.read(run_dir)
    out = {}
    for stage in manifest.stages:
        for ref in stage.outputs:
            out[ref.name] = {"sha256": ref.sha256, "fingerprint": ref.fingerprint, "rows": ref.rows}
    return out


def e5_reproducibility(cfg: dict[str, Any], paths: Paths) -> Path:
    run = ExperimentRun.start("E5", "Reproducibility of pipeline outputs", cfg, paths.results)
    runs_dir = paths.work / "reproducibility"
    ids: list[dict[str, dict[str, Any]]] = []
    run_names: list[str] = []
    env = {**os.environ, "VSDE_RUNS_DIR": str(runs_dir), "VSDE_LOG_LEVEL": "WARNING"}
    for i in range(cfg["repetitions"]):
        proc = subprocess.run(
            [sys.executable, "-m", "vsde.cli", "run", "--config", str(paths.pipeline)],
            cwd=paths.base,
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=1800,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"pipeline repetition {i} failed: {proc.stderr[-1500:]}")
        run_dir = Path(json.loads(proc.stdout[proc.stdout.index("{") :])["run_dir"])
        run_dir = run_dir if run_dir.is_absolute() else paths.base / run_dir
        run_names.append(run_dir.name)
        ids.append(_artifact_ids(run_dir))
    rows = []
    for name in ids[0]:
        shas = {r[name]["sha256"] for r in ids}
        fps = {r[name]["fingerprint"] for r in ids}
        rows.append(
            {
                "artifact": name,
                "rows": ids[0][name]["rows"],
                "sha256": ids[0][name]["sha256"],
                "fingerprint": ids[0][name]["fingerprint"],
                "identical_bytes": len(shas) == 1,
                "identical_content": len(fps) == 1,
            }
        )
    table = pl.DataFrame(rows)
    run.table("artifact_identity", table)
    fingerprints = {
        r["artifact"]: {"sha256": r["sha256"], "fingerprint": r["fingerprint"]} for r in rows
    }
    (run.root / "fingerprints.json").write_text(
        json.dumps(fingerprints, indent=2, sort_keys=True), encoding="utf-8"
    )
    run.metrics = {
        "repetitions": cfg["repetitions"],
        "runs": run_names,
        "artifacts": len(rows),
        "artifacts_identical_bytes": int(table.get_column("identical_bytes").sum()),
        "artifacts_identical_content": int(table.get_column("identical_content").sum()),
        "platform": sys.platform,
    }
    return run.finish()


# --------------------------------------------------------------------------- E6
def e6_lineage(cfg: dict[str, Any], paths: Paths) -> Path:
    run = ExperimentRun.start("E6", "Overhead of lineage tracking", cfg, paths.results)
    spec = load_sources(paths.sources)["cmapss"]
    rows = []
    for lineage in (False, True):
        case = {
            "kind": "pipeline",
            "config": str(paths.pipeline),
            "sources": str(paths.sources),
            "archive": str(spec.local_path(paths.raw)),
            "lineage": lineage,
            "base_dir": str(paths.base),
            "label": f"pipeline-lineage-{lineage}",
        }
        for res in repeat(case, repeats=cfg["repeats"], warmup=cfg["warmup"]):
            rows.append(
                {
                    "lineage": lineage,
                    "wall_s": res["wall_s"],
                    "delta_rss_mb": res["delta_rss_mb"],
                    "repeat": res["repeat"],
                }
            )
    detail = pl.DataFrame(rows)
    run.table("pipeline_runs", detail)
    summary = _summary(detail, ["lineage"], ["wall_s", "delta_rss_mb"])
    run.table("summary", summary)
    off = summary.filter(~pl.col("lineage")).get_column("wall_s_median").item()
    on = summary.filter(pl.col("lineage")).get_column("wall_s_median").item()
    run.metrics = {
        "median_wall_s_without_lineage": off,
        "median_wall_s_with_lineage": on,
        "overhead_s": on - off,
        "overhead_pct": 100 * (on - off) / off,
    }
    return run.finish()


# --------------------------------------------------------------------------- E7
def _synthetic_h5(path: Path, rows: int, seed: int) -> None:
    """N-CMAPSS-shaped file filled with random numbers. NOT engine data."""
    import h5py

    layout = {"A": 4, "W": 4, "X_s": 14, "X_v": 14, "T": 10, "Y": 1}
    rng = np.random.default_rng(seed)
    block = 500_000
    with h5py.File(path, "w") as h5:
        for g, ncol in layout.items():
            h5.create_dataset(f"{g}_var", data=np.array([f"{g}_{i}".encode() for i in range(ncol)]))
            ds = h5.create_dataset(
                f"{g}_dev", shape=(rows, ncol), dtype="f8", chunks=(min(rows, 65_536), ncol)
            )
            for start in range(0, rows, block):
                stop = min(rows, start + block)
                ds[start:stop] = rng.standard_normal((stop - start, ncol))


def e7_out_of_core(cfg: dict[str, Any], paths: Paths) -> Path:
    run = ExperimentRun.start(
        "E7", "Out-of-core HDF5 conversion on a synthetic file", cfg, paths.results
    )
    work = paths.work / "ooc"
    work.mkdir(parents=True, exist_ok=True)
    h5 = work / f"synthetic_{cfg['rows']}.h5"
    if not h5.exists():
        _synthetic_h5(h5, cfg["rows"], cfg["seed"])
    rows = []
    for chunk in cfg["chunk_rows"]:
        script = (
            "import json,sys,time,psutil,threading;"
            "from pathlib import Path;"
            "from vsde.bench.worker import _Sampler;"
            "from vsde.sources.ncmapss import convert_to_parquet;"
            "p=psutil.Process();b=p.memory_info().rss;s=_Sampler();s.start();t=time.perf_counter();"
            f"r=convert_to_parquet(Path(sys.argv[1]),Path(sys.argv[2]),'dev',chunk_rows={int(chunk)});"
            "w=time.perf_counter()-t;pk=s.stop();"
            "print(json.dumps({'wall_s':w,'delta_rss_mb':(pk-b)/2**20,'rows':r.rows,'row_groups':r.row_groups}))"
        )
        for i in range(cfg["repeats"]):
            out = work / f"out_{chunk}.parquet"
            proc = subprocess.run(
                [sys.executable, "-c", script, str(h5), str(out)],
                capture_output=True,
                text=True,
                check=True,
                timeout=3600,
            )
            res = json.loads(proc.stdout.strip().splitlines()[-1])
            rows.append({"chunk_rows": chunk, "repeat": i, **res})
            out.unlink(missing_ok=True)
    detail = pl.DataFrame(rows)
    run.table("conversion_runs", detail)
    summary = _summary(detail, ["chunk_rows"], ["wall_s", "delta_rss_mb"])
    run.table("summary", summary)
    run.metrics = {
        "input_bytes": h5.stat().st_size,
        "input_rows": cfg["rows"],
        "data": "SYNTHETIC random numbers in the N-CMAPSS layout - not engine data",
        "median_delta_rss_mb": {
            str(r["chunk_rows"]): r["delta_rss_mb_median"] for r in summary.to_dicts()
        },
        "median_wall_s": {str(r["chunk_rows"]): r["wall_s_median"] for r in summary.to_dicts()},
    }

    def draw(ax: Any) -> None:
        s = summary.sort("chunk_rows")
        ax.plot(s["chunk_rows"], s["delta_rss_mb_median"], marker="o")
        ax.set_xscale("log")
        ax.set_xlabel("chunk_rows (log)")
        ax.set_ylabel("median peak RSS increment (MB)")
        ax.set_title(f"E7 - converter memory vs chunk size ({cfg['rows']:,} synthetic rows)")

    _plot(run, "e7_memory_vs_chunk", draw)
    return run.finish()


# --------------------------------------------------------------------------- E8
def e8_ncmapss(cfg: dict[str, Any], paths: Paths) -> Path:
    run = ExperimentRun.start("E8", "N-CMAPSS ingestion on the real files", cfg, paths.results)
    spec = load_sources(paths.sources)["ncmapss"]
    if not spec.pinned or not spec.local_path(paths.raw).exists():
        run.metrics = {
            "status": "NOT YET EXECUTED",
            "reason": spec.status or "source not present locally",
        }
        return run.finish(status="not_executed", note=run.metrics["reason"])
    raise NotImplementedError(
        "E8 protocol is defined; implement once the archive layout is verified"
    )


EXPERIMENTS: dict[str, Callable[[dict[str, Any], Paths], Path]] = {
    "E1": e1_profile,
    "E2": e2_faults,
    "E3": e3_engines,
    "E4": e4_storage,
    "E5": e5_reproducibility,
    "E6": e6_lineage,
    "E7": e7_out_of_core,
    "E8": e8_ncmapss,
}

__all__ = ["ALL_FORMATS", "EXPERIMENTS", "Paths", "run_case"]
