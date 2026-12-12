"""Detection metrics for injected faults: contract validation vs an ad hoc baseline.

Detectors compared (all return the set of flagged truth row ids):

* ``adhoc_baseline`` - what a typical notebook does before modelling:
  ``df.isna().any(axis=1) | df.duplicated()`` in pandas.
* ``contract_quarantine`` - rows failing any *error* rule (what the pipeline drops).
* ``contract_all`` - rows failing any rule, including *warn* rules (what it reports).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import polars as pl

from vsde.faults.inject import TRUTH, Injection
from vsde.quality.contract import Bounds, Contract
from vsde.quality.validate import FAIL_PREFIX, validate
from vsde.schema import MEASUREMENT_COLUMNS


@dataclass(frozen=True, slots=True)
class Detection:
    detector: str
    tp: int
    fp: int
    fn: int

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else float("nan")

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else float("nan")

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        if np.isnan(p) or np.isnan(r) or p + r == 0:
            return 0.0 if self.tp == 0 else float("nan")
        return 2 * p * r / (p + r)


def score(name: str, flagged: set[int], truth: frozenset[int]) -> Detection:
    tp = len(flagged & truth)
    return Detection(name, tp, len(flagged) - tp, len(truth) - tp)


def adhoc_flags(frame: pl.DataFrame) -> np.ndarray:
    pdf = frame.drop(TRUTH).to_pandas()
    measurement = pdf[list(MEASUREMENT_COLUMNS)]
    mask = measurement.isna().any(axis=1) | pdf.duplicated(keep="first")
    return mask.to_numpy(dtype=bool)


def evaluate_injection(injection: Injection, contract: Contract, bounds: Bounds) -> list[Detection]:
    frame = injection.frame
    ids = frame.get_column(TRUTH).to_numpy()
    result = validate(frame.drop(TRUTH), contract, bounds)
    fail_cols = [c for c in result.flagged.columns if c.startswith(FAIL_PREFIX)]
    error_cols = [f"{FAIL_PREFIX}{r}" for r in result.error_rule_ids]
    quarantine = result.flagged.select(pl.any_horizontal(error_cols)).to_series().to_numpy()
    any_rule = result.flagged.select(pl.any_horizontal(fail_cols)).to_series().to_numpy()
    baseline = adhoc_flags(frame)
    truth = injection.corrupted
    return [
        score("adhoc_baseline", set(ids[baseline].tolist()), truth),
        score("contract_quarantine", set(ids[quarantine].tolist()), truth),
        score("contract_all", set(ids[any_rule].tolist()), truth),
    ]
