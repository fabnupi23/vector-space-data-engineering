"""Synthetic archive in the exact C-MAPSS file format, for tests, CI and demos.

The generated values are random numbers shaped like C-MAPSS (same 26 columns, trailing
spaces, one or six operating conditions, constant sensors in single-condition subsets, a
slow monotone drift towards failure). They are NOT engine data and must never be used to
report results. Real results come only from the pinned NASA archive.
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import numpy as np

from vsde.schema import SUBSETS

# Six (op1, op2, op3) operating points used for the multi-condition subsets.
_CONDITIONS = np.array(
    [
        [0.0, 0.0, 100.0],
        [10.0, 0.25, 100.0],
        [20.0, 0.70, 100.0],
        [25.0, 0.62, 60.0],
        [35.0, 0.84, 100.0],
        [42.0, 0.84, 100.0],
    ]
)
_CONSTANT = {0, 4, 9, 15, 17, 18}  # zero-based sensor indices kept constant (single-condition)


def _trajectory(rng: np.random.Generator, unit: int, cycles: int, multi: bool) -> list[str]:
    base = 100.0 + 50.0 * np.arange(21)
    lines = []
    for cycle in range(1, cycles + 1):
        cond = _CONDITIONS[rng.integers(0, 6)] if multi else _CONDITIONS[0]
        ops = cond + np.array([rng.normal(0, 0.002), rng.normal(0, 0.0002), 0.0])
        level = base * (1 + 0.02 * cond[0] / 42.0)
        drift = 1 + 0.01 * (cycle / cycles) ** 2
        sensors = level * drift + rng.normal(0, 0.5, 21)
        if not multi:
            for i in _CONSTANT:
                sensors[i] = level[i]
        fields = [str(unit), str(cycle), *(f"{v:.4f}" for v in ops), *(f"{v:.4f}" for v in sensors)]
        lines.append(" ".join(fields) + "  ")
    return lines


def build_archive(
    path: Path,
    *,
    units_train: int = 4,
    units_test: int = 3,
    seed: int = 7,
    subsets: tuple[str, ...] = SUBSETS,
) -> Path:
    rng = np.random.default_rng(seed)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for subset in subsets:
            multi = subset in ("FD002", "FD004")
            train: list[str] = []
            for unit in range(1, units_train + 1):
                train += _trajectory(rng, unit, int(rng.integers(40, 80)), multi)
            test: list[str] = []
            ruls: list[str] = []
            for unit in range(1, units_test + 1):
                total = int(rng.integers(50, 90))
                observed = int(rng.integers(15, total - 5))
                test += _trajectory(rng, unit, total, multi)[:observed]
                ruls.append(f"{total - observed} ")
            zf.writestr(f"train_{subset}.txt", "\n".join(train) + "\n")
            zf.writestr(f"test_{subset}.txt", "\n".join(test) + "\n")
            zf.writestr(f"RUL_{subset}.txt", "\n".join(ruls) + "\n")
        zf.writestr("readme.txt", "SYNTHETIC archive in C-MAPSS format - not engine data.\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(buffer.getvalue())
    return path
