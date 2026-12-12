"""Canonical schema of the C-MAPSS tables: the single source of truth for the data dictionary.

Sensor symbols, descriptions and units come from Table 2 of Saxena et al. (2008), which is
shipped inside the dataset archive. The dataset readme does NOT state that column
``sensor k`` corresponds to row ``k`` of that table; this positional mapping is a convention
used throughout the literature. It is therefore recorded here with
``mapping="assumed-positional"`` and column names stay neutral (``s1`` ... ``s21``).
"""

from __future__ import annotations

from dataclasses import dataclass

import polars as pl

SUBSETS: tuple[str, ...] = ("FD001", "FD002", "FD003", "FD004")
SPLITS: tuple[str, ...] = ("train", "test")

SETTING_COLUMNS: tuple[str, ...] = ("op1", "op2", "op3")
SENSOR_COLUMNS: tuple[str, ...] = tuple(f"s{i}" for i in range(1, 22))
RAW_COLUMNS: tuple[str, ...] = ("unit", "cycle", *SETTING_COLUMNS, *SENSOR_COLUMNS)
MEASUREMENT_COLUMNS: tuple[str, ...] = (*SETTING_COLUMNS, *SENSOR_COLUMNS)
KEY_COLUMNS: tuple[str, ...] = ("subset", "split", "unit", "cycle")
UNIT_KEY: tuple[str, ...] = ("subset", "split", "unit")

BRONZE_SCHEMA: dict[str, pl.DataType] = {
    "subset": pl.String(),
    "split": pl.String(),
    "source_file": pl.String(),
    "source_line": pl.Int32(),
    "unit": pl.Int32(),
    "cycle": pl.Int32(),
    **{c: pl.Float64() for c in MEASUREMENT_COLUMNS},
}

RUL_SCHEMA: dict[str, pl.DataType] = {
    "subset": pl.String(),
    "unit": pl.Int32(),
    "rul_at_last_cycle": pl.Int32(),
}


@dataclass(frozen=True, slots=True)
class SensorInfo:
    column: str
    symbol: str
    description: str
    unit: str
    mapping: str = "assumed-positional"


# Table 2, Saxena, Goebel, Simon & Eklund (2008), "Damage Propagation Modeling for Aircraft
# Engine Run-to-Failure Simulation", PHM08. Units as printed in the paper.
_TABLE2: tuple[tuple[str, str, str], ...] = (
    ("T2", "Total temperature at fan inlet", "degR"),
    ("T24", "Total temperature at LPC outlet", "degR"),
    ("T30", "Total temperature at HPC outlet", "degR"),
    ("T50", "Total temperature at LPT outlet", "degR"),
    ("P2", "Pressure at fan inlet", "psia"),
    ("P15", "Total pressure in bypass-duct", "psia"),
    ("P30", "Total pressure at HPC outlet", "psia"),
    ("Nf", "Physical fan speed", "rpm"),
    ("Nc", "Physical core speed", "rpm"),
    ("epr", "Engine pressure ratio (P50/P2)", "-"),
    ("Ps30", "Static pressure at HPC outlet", "psia"),
    ("phi", "Ratio of fuel flow to Ps30", "pps/psi"),
    ("NRf", "Corrected fan speed", "rpm"),
    ("NRc", "Corrected core speed", "rpm"),
    ("BPR", "Bypass ratio", "-"),
    ("farB", "Burner fuel-air ratio", "-"),
    ("htBleed", "Bleed enthalpy", "-"),
    ("Nf_dmd", "Demanded fan speed", "rpm"),
    ("PCNfR_dmd", "Demanded corrected fan speed", "rpm"),
    ("W31", "HPT coolant bleed", "lbm/s"),
    ("W32", "LPT coolant bleed", "lbm/s"),
)

SENSORS: tuple[SensorInfo, ...] = tuple(
    SensorInfo(column=col, symbol=sym, description=desc, unit=unit)
    for col, (sym, desc, unit) in zip(SENSOR_COLUMNS, _TABLE2, strict=True)
)

# Unit counts as stated in the dataset readme. They are checked against the files as a
# "documentation conformance" rule: the files are treated as the ground truth.
README_UNIT_COUNTS: dict[tuple[str, str], int] = {
    ("FD001", "train"): 100,
    ("FD001", "test"): 100,
    ("FD002", "train"): 260,
    ("FD002", "test"): 259,
    ("FD003", "train"): 100,
    ("FD003", "test"): 100,
    ("FD004", "train"): 248,
    ("FD004", "test"): 249,
}
