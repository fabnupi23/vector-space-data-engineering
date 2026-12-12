"""Measure ONE benchmark case in a fresh process and print one JSON line.

Usage: ``python -m vsde.bench.worker '<json case>'``

Running every repetition in its own interpreter gives each measurement the same starting
state (no warm caches inside the process, no memory left over by a previous case) and
makes the peak-memory figure attributable to that case alone.

Memory is reported two ways:

* ``peak_rss_sampled_mb`` - max resident set size sampled every 5 ms by a background
  thread *while the measured operation runs* (psutil; includes native allocations made by
  Polars/DuckDB/Arrow, which ``tracemalloc`` cannot see). Very short spikes between two
  samples can be missed.
* ``baseline_rss_mb`` - RSS right before the operation (interpreter + imports). The
  increment ``peak - baseline`` is the memory attributable to the operation.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

import psutil

_MB = 1024 * 1024


class _Sampler(threading.Thread):
    def __init__(self, interval: float = 0.005) -> None:
        super().__init__(daemon=True)
        self._proc = psutil.Process()
        self._interval = interval
        self._stop_event = threading.Event()
        self.peak = self._proc.memory_info().rss

    def run(self) -> None:
        while not self._stop_event.is_set():
            self.peak = max(self.peak, self._proc.memory_info().rss)
            time.sleep(self._interval)

    def stop(self) -> int:
        self._stop_event.set()
        self.join()
        self.peak = max(self.peak, self._proc.memory_info().rss)
        return self.peak


def _execute(case: dict[str, Any]) -> dict[str, Any]:
    kind = case["kind"]
    if kind == "engine":
        from vsde.bench.engines import ENGINES

        fn = ENGINES[case["engine"]]
        args = (
            Path(case["silver"]),
            Path(case["params"]),
            Path(case["rul"]),
            case["window"],
            case["cap"],
        )
        return {"op": lambda: fn(*args), "post": lambda r: {"rows": len(r)}}
    if kind == "storage_write":
        from vsde.bench.storage import write_format

        return {
            "op": lambda: write_format(
                Path(case["source"]), case["format"], Path(case["target"]), case.get("dsn")
            ),
            "post": lambda r: {"bytes": r},
        }
    if kind == "storage_query":
        from vsde.bench.storage import run_query

        return {
            "op": lambda: run_query(
                case["format"], Path(case["target"]), case["query"], case.get("dsn")
            ),
            "post": lambda r: {"result_rows": len(r)},
        }
    if kind == "pipeline":
        from vsde.pipeline.config import load_pipeline_config
        from vsde.pipeline.run import run_pipeline
        from vsde.sources.registry import load_sources

        cfg = load_pipeline_config(Path(case["config"]))
        spec = load_sources(Path(case["sources"]))[cfg.source] if case.get("verify", True) else None
        runs = Path(tempfile.mkdtemp(prefix="vsde-bench-"))

        def post(r: Any) -> dict[str, Any]:
            info = {"rows": r.rows, "status": r.status}
            shutil.rmtree(runs, ignore_errors=True)
            return info

        return {
            "op": lambda: run_pipeline(
                cfg,
                archive=Path(case["archive"]),
                runs_dir=runs,
                source=spec,
                lineage=case["lineage"],
                base_dir=Path(case.get("base_dir", ".")),
            ),
            "post": post,
        }
    raise ValueError(f"unknown case kind '{kind}'")


def measure(case: dict[str, Any]) -> dict[str, Any]:
    plan = _execute(case)
    proc = psutil.Process()
    baseline = proc.memory_info().rss
    sampler = _Sampler()
    sampler.start()
    t0 = time.perf_counter()
    try:
        result = plan["op"]()
    finally:
        wall = time.perf_counter() - t0
        peak = sampler.stop()
    return {
        "wall_s": wall,
        "baseline_rss_mb": baseline / _MB,
        "peak_rss_sampled_mb": peak / _MB,
        "delta_rss_mb": (peak - baseline) / _MB,
        **plan["post"](result),
    }


def main() -> None:  # pragma: no cover - exercised through subprocess in tests
    case = json.loads(sys.argv[1])
    print(json.dumps(measure(case)))


if __name__ == "__main__":  # pragma: no cover
    main()
