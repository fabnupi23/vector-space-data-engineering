"""Shared experiment infrastructure: result directories, environment capture, reference run.

Every execution writes ``experiments/results/<EID>/<UTC timestamp>/``::

    experiment.json   id, title, command, started/finished, status, environment, config
    metrics.json      headline numbers (only from this execution)
    tables/*.csv      full result tables
    figures/*.png     plots generated from the tables
    log.txt           log of the execution

and updates ``experiments/results/<EID>/LATEST`` with the directory name. Nothing in a
result directory is written by hand.
"""

from __future__ import annotations

import logging
import os
import platform
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import polars as pl
import psutil
import yaml

from vsde.lineage.manifest import RunManifest, code_version, environment, write_json
from vsde.pipeline.config import load_pipeline_config
from vsde.pipeline.run import run_pipeline
from vsde.sources.registry import load_sources

log = logging.getLogger(__name__)


def hardware() -> dict[str, Any]:
    vm = psutil.virtual_memory()
    return {
        "cpu": platform.processor() or platform.machine(),
        "logical_cpus": os.cpu_count(),
        "physical_cpus": psutil.cpu_count(logical=False),
        "ram_gb": round(vm.total / 1024**3, 1),
        "os": platform.platform(),
    }


def power_state() -> dict[str, Any] | None:
    """AC/battery state. Laptops throttle on battery, which invalidates timing comparisons."""
    battery = psutil.sensors_battery()
    if battery is None:
        return None
    return {"on_ac_power": battery.power_plugged, "battery_percent": battery.percent}


def system_load(sample_s: float = 1.0) -> dict[str, Any]:
    """Machine-wide load from *other* processes. Timings are only comparable on a quiet
    machine; recording this makes interference (another heavy application, memory
    pressure) visible in the result instead of silently inflating it."""
    me = os.getpid()
    # PID 0 is the idle pseudo-process on Windows (and the scheduler on Unix): not load.
    procs = [p for p in psutil.process_iter(["pid", "name"]) if p.info["pid"] not in (0, me)]
    for proc in procs:
        try:
            proc.cpu_percent(None)
        except psutil.Error:
            continue
    total = psutil.cpu_percent(interval=sample_s)
    busiest: list[tuple[float, str]] = []
    for proc in procs:
        try:
            busiest.append((proc.cpu_percent(None), proc.info["name"] or "?"))
        except psutil.Error:
            continue
    busiest.sort(reverse=True)
    vm = psutil.virtual_memory()
    return {
        "cpu_percent_total": total,
        "available_memory_gb": round(vm.available / 1024**3, 2),
        "top_other_processes": [
            {"name": name, "cpu_percent": round(cpu, 1)} for cpu, name in busiest[:3] if cpu > 0
        ],
    }


@dataclass(slots=True)
class ExperimentRun:
    eid: str
    title: str
    config: dict[str, Any]
    root: Path
    started: datetime = field(default_factory=lambda: datetime.now(UTC))
    metrics: dict[str, Any] = field(default_factory=dict)
    power_at_start: dict[str, Any] | None = field(default_factory=power_state)
    load_at_start: dict[str, Any] = field(default_factory=system_load)
    _handler: logging.Handler | None = None

    @property
    def tables(self) -> Path:
        return self.root / "tables"

    @property
    def figures(self) -> Path:
        return self.root / "figures"

    @classmethod
    def start(
        cls, eid: str, title: str, config: dict[str, Any], results_dir: Path
    ) -> ExperimentRun:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        root = results_dir / eid / stamp
        (root / "tables").mkdir(parents=True, exist_ok=False)
        (root / "figures").mkdir()
        run = cls(eid, title, config, root)
        handler = logging.FileHandler(root / "log.txt", encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        logging.getLogger().addHandler(handler)
        run._handler = handler
        log.info("experiment started", extra={"eid": eid, "dir": str(root)})
        return run

    def table(self, name: str, frame: pl.DataFrame) -> Path:
        path = self.tables / f"{name}.csv"
        frame.write_csv(path, float_precision=6)
        return path

    def finish(self, status: str = "completed", note: str | None = None) -> Path:
        finished = datetime.now(UTC)
        write_json(self.root / "metrics.json", self.metrics)
        write_json(
            self.root / "experiment.json",
            {
                "id": self.eid,
                "title": self.title,
                "status": status,
                "note": note,
                "command": " ".join(["vsde", *sys.argv[1:]]) if sys.argv else None,
                "started_at": self.started.isoformat(),
                "finished_at": finished.isoformat(),
                "duration_s": round((finished - self.started).total_seconds(), 1),
                "config": self.config,
                "environment": environment(),
                "hardware": hardware(),
                "power": {"at_start": self.power_at_start, "at_finish": power_state()},
                "system_load": {"at_start": self.load_at_start, "at_finish": system_load()},
                "code": code_version(),
            },
        )
        (self.root.parent / "LATEST").write_text(self.root.name + "\n", encoding="utf-8")
        if self._handler is not None:
            logging.getLogger().removeHandler(self._handler)
            self._handler.close()
        log.info("experiment finished", extra={"eid": self.eid, "status": status})
        return self.root


def load_experiment_config(path: Path) -> dict[str, Any]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or "id" not in raw:
        raise ValueError(f"{path}: experiment config must be a mapping with an 'id'")
    return raw


def reference_run(work_dir: Path, raw_dir: Path, pipeline_config: Path, sources_file: Path) -> Path:
    """A verified, lineage-enabled pipeline run reused by experiments (same config hash)."""
    cfg = load_pipeline_config(pipeline_config)
    spec = load_sources(sources_file)[cfg.source]
    runs_dir = work_dir / "reference_runs"
    from vsde.hashing import config_hash

    wanted = config_hash(cfg.model_dump(mode="json"))
    if runs_dir.exists():
        for candidate in sorted(runs_dir.iterdir(), reverse=True):
            try:
                manifest = RunManifest.read(candidate)
            except (OSError, ValueError):
                continue
            if manifest.config_hash == wanted and manifest.status == "succeeded":
                return candidate
    summary = run_pipeline(cfg, archive=spec.local_path(raw_dir), runs_dir=runs_dir, source=spec)
    return summary.run_dir
