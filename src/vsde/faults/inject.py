"""Controlled fault injection with row-level ground truth (experiment E2).

Each injector corrupts a clean bronze table at a given rate with a seeded RNG and returns
the corrupted table together with the set of ``__truth__`` row ids it corrupted. Row ids
are attached before injection (``__truth__`` column), so duplicates and reordered rows can be
traced back. Detection quality is then measured as precision/recall of the rows flagged by
a validator against that set.

Fault catalogue (rationale in scientific_publication/03_methodology/experimental_protocol.md):

=================  ============================================  =========================
fault              corruption                                     designed to be caught by
=================  ============================================  =========================
null_value         one measurement set to null                    not_null
duplicate_row      exact copy inserted right after the original   unique_key
cycle_swap         cycle values of two adjacent rows exchanged    cycle_sequence
out_of_range       value moved 5 observed ranges above its max    value_range
unit_change        temperature sensor converted degR -> K (x5/9)  value_range
stuck_sensor       sensor frozen for 10 consecutive cycles        flatline (warn)
offset_drift       +3 std (within unit and operating condition)   nothing (control)
=================  ============================================  =========================

``offset_drift`` is a deliberately *undetectable-by-design* control: a contract of
schema/range/sequence rules is not expected to catch plausible in-range drift, and the
experiment reports that limitation instead of hiding it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import polars as pl

from vsde.schema import MEASUREMENT_COLUMNS, UNIT_KEY

TRUTH = "__truth__"
TEMPERATURE_SENSORS = ("s2", "s3", "s4")  # T24, T30, T50 (Table 2, assumed mapping)
CONTINUOUS_SENSORS = ("s2", "s3", "s4", "s7", "s9", "s11", "s12", "s14", "s15", "s20", "s21")
STUCK_RUN = 10


@dataclass(frozen=True, slots=True)
class Injection:
    frame: pl.DataFrame
    corrupted: frozenset[int]  # truth row ids
    fault: str
    rate: float
    seed: int


def attach_truth(frame: pl.DataFrame) -> pl.DataFrame:
    return frame.with_row_index(TRUTH).with_columns(pl.col(TRUTH).cast(pl.Int64))


def _n(frame: pl.DataFrame, rate: float) -> int:
    if not 0 < rate < 0.5:
        raise ValueError("rate must be in (0, 0.5)")
    return max(1, round(frame.height * rate))


def _set_values(
    frame: pl.DataFrame, rows: np.ndarray, column: str, values: np.ndarray
) -> pl.DataFrame:
    col = frame.get_column(column).to_numpy().copy()
    col[rows] = values
    return frame.with_columns(pl.Series(column, col, dtype=frame.schema[column]))


def _null_value(
    frame: pl.DataFrame, rate: float, rng: np.random.Generator
) -> tuple[pl.DataFrame, set[int]]:
    rows = rng.choice(frame.height, _n(frame, rate), replace=False)
    cols = rng.choice(len(MEASUREMENT_COLUMNS), len(rows))
    out = frame
    for col_idx in np.unique(cols):
        name = MEASUREMENT_COLUMNS[col_idx]
        target = rows[cols == col_idx]
        mask = np.zeros(frame.height, dtype=bool)
        mask[target] = True
        out = out.with_columns(
            pl.when(pl.Series(mask)).then(None).otherwise(pl.col(name)).alias(name)
        )
    return out, set(frame.get_column(TRUTH).to_numpy()[rows].tolist())


def _duplicate_row(
    frame: pl.DataFrame, rate: float, rng: np.random.Generator
) -> tuple[pl.DataFrame, set[int]]:
    rows = np.sort(rng.choice(frame.height, _n(frame, rate), replace=False))
    next_id = int(frame.get_column(TRUTH).max()) + 1  # type: ignore[arg-type]
    copies = frame[rows.tolist()].with_columns(
        pl.Series(TRUTH, np.arange(next_id, next_id + len(rows), dtype=np.int64))
    )
    # Interleave: each copy goes directly after its original (stable sort on position).
    pos_orig = np.arange(frame.height, dtype=np.float64)
    pos_copy = rows.astype(np.float64) + 0.5
    combined = pl.concat([frame, copies]).with_columns(
        pl.Series("__pos", np.concatenate([pos_orig, pos_copy]))
    )
    out = combined.sort("__pos").drop("__pos")
    return out, set(copies.get_column(TRUTH).to_list())


def _cycle_swap(
    frame: pl.DataFrame, rate: float, rng: np.random.Generator
) -> tuple[pl.DataFrame, set[int]]:
    # Candidate i: row i and i+1 belong to the same unit. Pairs must not overlap.
    same = (
        frame.select((pl.struct(UNIT_KEY) == pl.struct(UNIT_KEY).shift(-1)).fill_null(False))
        .to_series()
        .to_numpy()
    )
    candidates = np.flatnonzero(same)
    chosen: list[int] = []
    taken: set[int] = set()
    for i in rng.permutation(candidates):
        if len(chosen) * 2 >= _n(frame, rate):
            break
        if i in taken or i + 1 in taken or i - 1 in taken or i + 2 in taken:
            continue
        chosen.append(int(i))
        taken.update((int(i), int(i) + 1))
    cycles = frame.get_column("cycle").to_numpy().copy()
    for i in chosen:
        cycles[i], cycles[i + 1] = cycles[i + 1], cycles[i]
    out = frame.with_columns(pl.Series("cycle", cycles, dtype=pl.Int32))
    ids = frame.get_column(TRUTH).to_numpy()
    return out, {int(ids[j]) for i in chosen for j in (i, i + 1)}


def _out_of_range(
    frame: pl.DataFrame, rate: float, rng: np.random.Generator
) -> tuple[pl.DataFrame, set[int]]:
    rows = rng.choice(frame.height, _n(frame, rate), replace=False)
    cols = rng.choice(CONTINUOUS_SENSORS, len(rows))
    out = frame
    for name in np.unique(cols):
        values = frame.get_column(str(name)).to_numpy()
        high, span = float(values.max()), float(values.max() - values.min())
        target = rows[cols == name]
        out = _set_values(out, target, str(name), np.full(len(target), high + 5 * span))
    return out, set(frame.get_column(TRUTH).to_numpy()[rows].tolist())


def _unit_change(
    frame: pl.DataFrame, rate: float, rng: np.random.Generator
) -> tuple[pl.DataFrame, set[int]]:
    rows = rng.choice(frame.height, _n(frame, rate), replace=False)
    cols = rng.choice(TEMPERATURE_SENSORS, len(rows))
    out = frame
    for name in np.unique(cols):
        target = rows[cols == name]
        current = out.get_column(str(name)).to_numpy()[target]
        out = _set_values(out, target, str(name), current * 5.0 / 9.0)
    return out, set(frame.get_column(TRUTH).to_numpy()[rows].tolist())


def _unit_runs(frame: pl.DataFrame, length: int) -> np.ndarray:
    """Start indices i such that rows i..i+length-1 belong to one unit."""
    keys = (
        frame.select(
            (pl.struct(UNIT_KEY) != pl.struct(UNIT_KEY).shift(1)).fill_null(True).cum_sum()
        )
        .to_series()
        .to_numpy()
    )
    if frame.height < length:
        return np.empty(0, dtype=np.int64)
    window_ok = keys[: frame.height - length + 1] == keys[length - 1 :]
    return np.flatnonzero(window_ok)


def _stuck_sensor(
    frame: pl.DataFrame, rate: float, rng: np.random.Generator
) -> tuple[pl.DataFrame, set[int]]:
    starts = _unit_runs(frame, STUCK_RUN)
    target_rows = _n(frame, rate)
    used = np.zeros(frame.height, dtype=bool)
    truth: set[int] = set()
    out = frame
    ids = frame.get_column(TRUTH).to_numpy()
    for start in rng.permutation(starts):
        if len(truth) >= target_rows:
            break
        block = np.arange(start, start + STUCK_RUN)
        if used[max(0, start - 1) : start + STUCK_RUN + 1].any():
            continue
        name = str(rng.choice(CONTINUOUS_SENSORS))
        value = out.get_column(name).to_numpy()[start]
        out = _set_values(out, block, name, np.full(STUCK_RUN, value))
        used[block] = True
        # The first row of a frozen run carries its true value: it is not corrupted.
        truth.update(int(i) for i in ids[block[1:]])
    return out, truth


def _offset_drift(
    frame: pl.DataFrame, rate: float, rng: np.random.Generator
) -> tuple[pl.DataFrame, set[int]]:
    rows = rng.choice(frame.height, _n(frame, rate), replace=False)
    cols = rng.choice(CONTINUOUS_SENSORS, len(rows))
    out = frame
    for name in np.unique(cols):
        target = rows[cols == name]
        # Std within the unit's trajectory AND operating condition: the global std (and
        # even the per-unit std) is inflated by the six operating conditions of
        # FD002/FD004 and would make the "subtle" drift gross.
        regime = [*UNIT_KEY, pl.col("op1").round(0), pl.col("op2").round(2), pl.col("op3").round(0)]
        unit_std = (
            frame.select(pl.col(str(name)).std().over(regime).fill_null(0.0))
            .to_series()
            .to_numpy()[target]
        )
        current = out.get_column(str(name)).to_numpy()[target]
        out = _set_values(out, target, str(name), current + 3 * unit_std)
    return out, set(frame.get_column(TRUTH).to_numpy()[rows].tolist())


INJECTORS: dict[
    str, Callable[[pl.DataFrame, float, np.random.Generator], tuple[pl.DataFrame, set[int]]]
] = {
    "null_value": _null_value,
    "duplicate_row": _duplicate_row,
    "cycle_swap": _cycle_swap,
    "out_of_range": _out_of_range,
    "unit_change": _unit_change,
    "stuck_sensor": _stuck_sensor,
    "offset_drift": _offset_drift,
}


def inject(frame: pl.DataFrame, fault: str, rate: float, seed: int) -> Injection:
    if fault not in INJECTORS:
        raise ValueError(f"unknown fault '{fault}'; known: {sorted(INJECTORS)}")
    if TRUTH not in frame.columns:
        frame = attach_truth(frame)
    rng = np.random.default_rng(seed)
    out, truth = INJECTORS[fault](frame, rate, rng)
    return Injection(out, frozenset(truth), fault, rate, seed)
