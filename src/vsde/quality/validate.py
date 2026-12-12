"""Contract evaluation producing row-level failure masks.

Every row rule becomes one boolean column ``__fail__<rule_id>``. Row-level masks (rather
than a pass/fail verdict per table) are what make the fault-injection experiment possible:
the set of rows a rule flags is compared with the set of rows that were corrupted.

Rows failing any ``error`` rule are quarantined; ``warn`` rules are reported only.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import polars as pl

from vsde.quality.contract import (
    Bounds,
    Contract,
    FlatlineRule,
    NotNullRule,
    RangeRule,
    SequenceRule,
    UniqueRule,
    expand_columns,
)
from vsde.schema import BRONZE_SCHEMA, README_UNIT_COUNTS

FAIL_PREFIX = "__fail__"
ROW_ID = "__row__"
_SAMPLE = 5


class SchemaError(ValueError):
    """The input does not conform to the bronze schema; row rules cannot run."""


@dataclass(slots=True)
class RuleOutcome:
    rule_id: str
    kind: str
    severity: str
    failed_rows: int
    samples: list[dict[str, Any]] = field(default_factory=list)
    detail: str = ""

    @property
    def passed(self) -> bool:
        return self.failed_rows == 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "kind": self.kind,
            "severity": self.severity,
            "passed": self.passed,
            "failed_rows": self.failed_rows,
            "samples": self.samples,
            "detail": self.detail,
        }


@dataclass(slots=True)
class ValidationResult:
    contract: str
    contract_version: int
    rows_in: int
    flagged: pl.DataFrame  # input rows + __row__ + one __fail__ column per row rule
    rule_outcomes: list[RuleOutcome]
    table_outcomes: list[RuleOutcome]

    @property
    def error_rule_ids(self) -> list[str]:
        return [o.rule_id for o in self.rule_outcomes if o.severity == "error"]

    def error_mask(self) -> pl.Series:
        cols = [f"{FAIL_PREFIX}{r}" for r in self.error_rule_ids]
        if not cols:
            return pl.Series("error", [False] * self.flagged.height)
        return self.flagged.select(pl.any_horizontal(cols).alias("error")).to_series()

    def split(self) -> tuple[pl.DataFrame, pl.DataFrame]:
        """Return (passed rows without helper columns, quarantined rows + failed rule ids)."""
        mask = self.error_mask()
        helper = [c for c in self.flagged.columns if c.startswith(FAIL_PREFIX)] + [ROW_ID]
        passed = self.flagged.filter(~mask).drop(helper)
        failed_ids = pl.concat_list(
            [
                pl.when(pl.col(f"{FAIL_PREFIX}{r}")).then(pl.lit(r)).otherwise(None)
                for r in self.error_rule_ids
            ]
        ).list.drop_nulls()
        quarantined = (
            self.flagged.filter(mask).with_columns(failed_ids.alias("failed_rules")).drop(helper)
        )
        return passed, quarantined

    def report(self) -> dict[str, Any]:
        mask = self.error_mask()
        quarantined = int(mask.sum())
        return {
            "contract": self.contract,
            "contract_version": self.contract_version,
            "rows_in": self.rows_in,
            "rows_passed": self.rows_in - quarantined,
            "rows_quarantined": quarantined,
            "row_rules": [o.as_dict() for o in self.rule_outcomes],
            "table_rules": [o.as_dict() for o in self.table_outcomes],
            "status": self.status,
        }

    @property
    def status(self) -> str:
        if any(o.severity == "error" and not o.passed for o in self.table_outcomes):
            return "failed"
        if any(not o.passed for o in [*self.rule_outcomes, *self.table_outcomes]):
            return "passed_with_findings"
        return "passed"


def check_schema(frame: pl.DataFrame) -> None:
    missing = [c for c in BRONZE_SCHEMA if c not in frame.columns]
    wrong = [
        f"{c}: {frame.schema[c]} != {t}"
        for c, t in BRONZE_SCHEMA.items()
        if c in frame.columns and frame.schema[c] != t
    ]
    extra = [c for c in frame.columns if c not in BRONZE_SCHEMA]
    problems = []
    if missing:
        problems.append(f"missing columns {missing}")
    if wrong:
        problems.append(f"type mismatch {wrong}")
    if extra:
        problems.append(f"unexpected columns {extra}")
    if problems:
        raise SchemaError("; ".join(problems))


def _range_expr(rule: RangeRule, bounds: Bounds) -> pl.Expr:
    parts: list[pl.Expr] = []
    for col in expand_columns(rule.columns):
        for subset, per_col in bounds.bounds.items():
            if col not in per_col:
                continue
            low, high = per_col[col]
            parts.append(
                (pl.col("subset") == subset)
                & pl.col(col).is_not_null()
                & ((pl.col(col) < low) | (pl.col(col) > high) | pl.col(col).is_nan())
            )
    return pl.any_horizontal(parts) if parts else pl.lit(False)


def _flatline_expr(rule: FlatlineRule, group: list[str]) -> pl.Expr:
    parts: list[pl.Expr] = []
    for col in expand_columns(rule.columns):
        changed = (pl.col(col) != pl.col(col).shift(1)).fill_null(True)
        run_id = changed.cast(pl.Int32).cum_sum().over(group)
        run_len = pl.len().over([*group, run_id.alias(f"__run_{col}")])
        parts.append(run_len >= rule.min_run)
    return pl.any_horizontal(parts) if parts else pl.lit(False)


def _rule_expr(
    rule: NotNullRule | UniqueRule | SequenceRule | RangeRule | FlatlineRule,
    contract: Contract,
    bounds: Bounds | None,
) -> pl.Expr:
    group = contract.group_by
    if isinstance(rule, NotNullRule):
        cols = expand_columns(rule.columns)
        return pl.any_horizontal([pl.col(c).is_null() | pl.col(c).is_nan() for c in cols])
    if isinstance(rule, UniqueRule):
        return ~pl.struct(expand_columns(rule.columns)).is_first_distinct()
    if isinstance(rule, SequenceRule):
        # Position among first-distinct keys, so a duplicated row does not shift the
        # expected sequence of every later row (no cascading false positives).
        key = pl.struct([*group, rule.column])
        first = key.is_first_distinct()
        position = first.cast(pl.Int32).cum_sum().over(group) + (rule.start - 1)
        return first & (pl.col(rule.column) != position)
    if isinstance(rule, RangeRule):
        if bounds is None:
            raise ValueError(f"rule '{rule.id}' needs a bounds file")
        return _range_expr(rule, bounds)
    return _flatline_expr(rule, group)


def _samples(frame: pl.DataFrame, fail_col: str) -> list[dict[str, Any]]:
    keys = [c for c in ("subset", "split", "unit", "cycle", "source_line") if c in frame.columns]
    return frame.filter(pl.col(fail_col)).select(keys).head(_SAMPLE).to_dicts()


def _table_rules(
    frame: pl.DataFrame, contract: Contract, rul: pl.DataFrame | None
) -> list[RuleOutcome]:
    outcomes: list[RuleOutcome] = []
    if contract.check_documented_unit_counts:
        observed = {
            (r["subset"], r["split"]): r["units"]
            for r in frame.group_by("subset", "split")
            .agg(pl.col("unit").n_unique().alias("units"))
            .to_dicts()
        }
        mismatches = [
            {"subset": s, "split": sp, "documented": n, "observed": observed[(s, sp)]}
            for (s, sp), n in README_UNIT_COUNTS.items()
            if (s, sp) in observed and observed[(s, sp)] != n
        ]
        outcomes.append(
            RuleOutcome(
                "documented_unit_counts",
                "documentation_conformance",
                "warn",
                len(mismatches),
                mismatches,
                "unit counts per subset/split compared with the dataset readme",
            )
        )
    if contract.check_rul_coverage and rul is not None:
        test_units = frame.filter(pl.col("split") == "test").select("subset", "unit").unique()
        rul_units = rul.select("subset", "unit").unique()
        missing = test_units.join(rul_units, on=["subset", "unit"], how="anti")
        orphan = rul_units.join(test_units, on=["subset", "unit"], how="anti").filter(
            pl.col("subset").is_in(test_units["subset"].unique().implode())
        )
        problems = missing.height + orphan.height
        outcomes.append(
            RuleOutcome(
                "rul_coverage",
                "referential_integrity",
                "error",
                problems,
                [*missing.head(_SAMPLE).to_dicts(), *orphan.head(_SAMPLE).to_dicts()],
                "every test unit has exactly one ground-truth RUL value and vice versa",
            )
        )
    return outcomes


def validate(
    frame: pl.DataFrame,
    contract: Contract,
    bounds: Bounds | None = None,
    rul: pl.DataFrame | None = None,
) -> ValidationResult:
    check_schema(frame)
    flagged = frame.with_row_index(ROW_ID).with_columns(
        [
            _rule_expr(rule, contract, bounds).fill_null(False).alias(f"{FAIL_PREFIX}{rule.id}")
            for rule in contract.rules
        ]
    )
    outcomes = []
    for rule in contract.rules:
        col = f"{FAIL_PREFIX}{rule.id}"
        failed = int(flagged.get_column(col).sum())
        outcomes.append(
            RuleOutcome(
                rule.id,
                rule.kind,
                rule.severity,
                failed,
                _samples(flagged, col) if failed else [],
                rule.description,
            )
        )
    return ValidationResult(
        contract=contract.name,
        contract_version=contract.version,
        rows_in=frame.height,
        flagged=flagged,
        rule_outcomes=outcomes,
        table_outcomes=_table_rules(frame, contract, rul),
    )
