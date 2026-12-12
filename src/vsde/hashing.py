"""Content hashing used for provenance and reproducibility checks.

Two kinds of identity are tracked for every data artifact:

* ``sha256_file`` - the byte-level hash of the file on disk. It changes whenever the
  encoder changes (library version, compression level, row-group layout).
* ``frame_fingerprint`` - a *logical* hash of the table content: column names, logical
  types and the IEEE-754 / UTF-8 bytes of every value in row order. It is independent of
  the storage format, so a table written as CSV, Parquet or DuckDB has the same fingerprint
  when the values are the same.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

_CHUNK = 1 << 20


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_json(obj: Any) -> bytes:
    """Deterministic JSON encoding (sorted keys, no whitespace) used for config hashing."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def config_hash(obj: Any) -> str:
    return sha256_bytes(canonical_json(obj))


def _column_bytes(series: pl.Series) -> bytes:
    dtype = series.dtype
    validity = (~series.is_null()).to_numpy().astype(np.uint8).tobytes()
    if dtype.is_float():
        values = series.cast(pl.Float64).fill_null(0.0).to_numpy().astype("<f8")
        # Normalise NaN payloads and -0.0 so that equal values hash equally.
        values = np.where(np.isnan(values), np.nan, values) + 0.0
        return validity + values.tobytes()
    if dtype.is_integer() or dtype == pl.Boolean:
        values = series.cast(pl.Int64).fill_null(0).to_numpy().astype("<i8")
        return validity + values.tobytes()
    if dtype.is_nested():
        encoded = [json.dumps(v, sort_keys=True, default=str) for v in series.to_list()]
        return validity + "\x00".join(encoded).encode("utf-8")
    text = series.cast(pl.String).fill_null("")
    return validity + "\x00".join(text.to_list()).encode("utf-8")


def _logical_type(dtype: pl.DataType) -> str:
    if dtype.is_float():
        return "float"
    if dtype.is_integer():
        return "int"
    if dtype == pl.Boolean:
        return "bool"
    if dtype.is_nested():
        return "nested"
    return "string"


def frame_fingerprint(frame: pl.DataFrame) -> str:
    """Logical SHA-256 of a table's content in its current row order."""
    digest = hashlib.sha256()
    header = [(name, _logical_type(dtype)) for name, dtype in frame.schema.items()]
    digest.update(canonical_json({"columns": header, "rows": frame.height}))
    for name in frame.columns:
        digest.update(_column_bytes(frame.get_column(name)))
    return digest.hexdigest()
