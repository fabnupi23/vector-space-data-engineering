"""Repeat benchmark cases in fresh subprocesses and summarise them robustly.

Each case runs ``warmup`` discarded times (to warm the OS file cache, so all engines read
from the same cache state) and then ``repeats`` measured times. Summaries use the median
and the inter-quartile range, which are less sensitive than mean/std to the occasional
slow run caused by background activity on a desktop machine.
"""

from __future__ import annotations

import json
import logging
import subprocess
import sys
from typing import Any

import numpy as np

log = logging.getLogger(__name__)


class BenchmarkError(RuntimeError):
    pass


def run_case(case: dict[str, Any], timeout: float = 1800) -> dict[str, Any]:
    proc = subprocess.run(
        [sys.executable, "-m", "vsde.bench.worker", json.dumps(case)],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        raise BenchmarkError(f"case {case} failed: {proc.stderr[-2000:]}")
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
    if not lines:
        raise BenchmarkError(f"case {case} produced no result: {proc.stdout[-500:]}")
    return dict(json.loads(lines[-1]))


def repeat(case: dict[str, Any], *, repeats: int, warmup: int = 1) -> list[dict[str, Any]]:
    for _ in range(warmup):
        run_case(case)
    out = []
    for i in range(repeats):
        res = run_case(case)
        res["repeat"] = i
        out.append(res)
    log.info("case measured", extra={"case": case.get("label", case["kind"]), "repeats": repeats})
    return out


def summarise(values: list[float]) -> dict[str, float]:
    arr = np.asarray(values, dtype=np.float64)
    q1, med, q3 = np.percentile(arr, [25, 50, 75])
    return {
        "median": float(med),
        "q1": float(q1),
        "q3": float(q3),
        "iqr": float(q3 - q1),
        "min": float(arr.min()),
        "max": float(arr.max()),
        "n": int(arr.size),
    }
