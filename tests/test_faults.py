from __future__ import annotations

import polars as pl
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from vsde.faults.evaluate import Detection, adhoc_flags, evaluate_injection, score
from vsde.faults.inject import INJECTORS, STUCK_RUN, TRUTH, inject
from vsde.quality.contract import Bounds, Contract


@pytest.mark.parametrize("fault", sorted(INJECTORS))
def test_injection_is_deterministic_and_non_empty(bronze: pl.DataFrame, fault: str) -> None:
    a = inject(bronze, fault, 0.02, seed=3)
    b = inject(bronze, fault, 0.02, seed=3)
    c = inject(bronze, fault, 0.02, seed=4)
    assert a.corrupted == b.corrupted
    assert a.frame.equals(b.frame)
    assert len(a.corrupted) > 0
    assert not a.frame.equals(c.frame)
    assert not bronze.equals(a.frame.drop(TRUTH))


def test_rate_validation(bronze: pl.DataFrame) -> None:
    with pytest.raises(ValueError, match="rate"):
        inject(bronze, "null_value", 0.6, 0)
    with pytest.raises(ValueError, match="unknown fault"):
        inject(bronze, "gremlins", 0.1, 0)


def test_duplicates_are_inserted_after_their_original(bronze: pl.DataFrame) -> None:
    inj = inject(bronze, "duplicate_row", 0.01, 0)
    assert inj.frame.height == bronze.height + len(inj.corrupted)
    ids = inj.frame.get_column(TRUTH).to_list()
    for copy_id in inj.corrupted:
        pos = ids.index(copy_id)
        original, copy = inj.frame.row(pos - 1, named=True), inj.frame.row(pos, named=True)
        original.pop(TRUTH)
        copy.pop(TRUTH)
        assert original == copy


def test_stuck_runs_have_expected_length(bronze: pl.DataFrame) -> None:
    inj = inject(bronze, "stuck_sensor", 0.02, 1)
    assert len(inj.corrupted) % (STUCK_RUN - 1) == 0


@pytest.mark.parametrize(
    ("fault", "detector"),
    [
        ("null_value", "contract_quarantine"),
        ("duplicate_row", "contract_quarantine"),
        ("cycle_swap", "contract_quarantine"),
        ("out_of_range", "contract_quarantine"),
        ("unit_change", "contract_quarantine"),
        ("stuck_sensor", "contract_all"),
    ],
)
def test_designed_detector_has_full_recall(
    bronze: pl.DataFrame, contract: Contract, bounds: Bounds, fault: str, detector: str
) -> None:
    inj = inject(bronze, fault, 0.01, 0)
    det = {d.detector: d for d in evaluate_injection(inj, contract, bounds)}[detector]
    assert det.recall == 1.0


def test_adhoc_baseline_misses_semantic_faults(
    bronze: pl.DataFrame, contract: Contract, bounds: Bounds
) -> None:
    for fault in ("cycle_swap", "out_of_range", "unit_change"):
        inj = inject(bronze, fault, 0.01, 0)
        det = {d.detector: d for d in evaluate_injection(inj, contract, bounds)}["adhoc_baseline"]
        assert det.tp == 0


def test_adhoc_flags_nulls_and_duplicates(bronze: pl.DataFrame) -> None:
    inj = inject(bronze, "null_value", 0.01, 0)
    assert int(adhoc_flags(inj.frame).sum()) == len(inj.corrupted)


@settings(
    max_examples=15, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(seed=st.integers(0, 10_000), rate=st.sampled_from([0.005, 0.02, 0.1]))
def test_property_duplicates_always_caught_without_false_positives(
    bronze: pl.DataFrame, contract: Contract, bounds: Bounds, seed: int, rate: float
) -> None:
    inj = inject(bronze, "duplicate_row", rate, seed)
    det = {d.detector: d for d in evaluate_injection(inj, contract, bounds)}["contract_quarantine"]
    assert det.recall == 1.0 and det.fp == 0


def test_detection_metrics_edge_cases() -> None:
    assert score("x", set(), frozenset()).f1 == 0.0
    d = Detection("x", tp=0, fp=0, fn=3)
    assert d.recall == 0.0
    assert d.precision != d.precision  # NaN: nothing flagged
    perfect = score("x", {1, 2}, frozenset({1, 2}))
    assert (perfect.precision, perfect.recall, perfect.f1) == (1.0, 1.0, 1.0)
    half = score("x", {1, 3}, frozenset({1, 2}))
    assert half.f1 == pytest.approx(0.5)
