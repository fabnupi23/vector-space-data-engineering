"""Out-of-core HDF5 -> Parquet conversion for N-CMAPSS-style files.

N-CMAPSS files are several GB each, which is the same order of magnitude as the 16 GB of
RAM of the reference workstation. The converter therefore never materialises a whole
array: it reads aligned row blocks from every HDF5 dataset of a split and appends them to
a Parquet file row group by row group, so peak memory is bounded by ``chunk_rows``.

The expected layout (``W_<split>``, ``X_s_<split>``, ``X_v_<split>``, ``T_<split>``,
``Y_<split>``, ``A_<split>`` plus ``*_var`` name arrays) follows the data descriptor of
Arias Chao et al. (2021). STATUS: verified only against synthetic files with that layout;
the official archive was not downloadable when this module was written (HTTP 403,
2026-12-11). The layout is a parameter, so a mismatch is fixed in configuration.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

import h5py
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

log = logging.getLogger(__name__)

DEFAULT_GROUPS: tuple[str, ...] = ("A", "W", "X_s", "X_v", "T", "Y")


class LayoutError(ValueError):
    """The HDF5 file does not have the expected datasets or shapes."""


@dataclass(frozen=True, slots=True)
class ConversionResult:
    rows: int
    columns: list[str]
    row_groups: int
    output: Path


def _names(h5: h5py.File, group: str) -> list[str]:
    var = f"{group}_var"
    if var not in h5:
        raise LayoutError(f"missing dataset '{var}'")
    return [n.decode() if isinstance(n, bytes) else str(n) for n in np.asarray(h5[var]).ravel()]


def _datasets(h5: h5py.File, split: str, groups: Sequence[str]) -> list[tuple[str, list[str]]]:
    found: list[tuple[str, list[str]]] = []
    n_rows: int | None = None
    for group in groups:
        key = f"{group}_{split}"
        if key not in h5:
            raise LayoutError(f"missing dataset '{key}'")
        shape = h5[key].shape
        if len(shape) != 2:
            raise LayoutError(f"'{key}' must be 2-D, got shape {shape}")
        names = _names(h5, group)
        if len(names) != shape[1]:
            raise LayoutError(f"'{key}' has {shape[1]} columns but {len(names)} names")
        if n_rows is not None and shape[0] != n_rows:
            raise LayoutError(f"'{key}' has {shape[0]} rows, expected {n_rows}")
        n_rows = shape[0]
        found.append((key, names))
    return found


def iter_blocks(
    path: Path, split: str, *, chunk_rows: int, groups: Sequence[str] = DEFAULT_GROUPS
) -> Iterator[pa.Table]:
    """Yield aligned row blocks of all groups as Arrow tables (float64 columns)."""
    if chunk_rows <= 0:
        raise ValueError("chunk_rows must be positive")
    with h5py.File(path, "r") as h5:
        datasets = _datasets(h5, split, groups)
        total = h5[datasets[0][0]].shape[0]
        seen: set[str] = set()
        for _, names in datasets:
            dup = seen.intersection(names)
            if dup:
                raise LayoutError(f"duplicate column names across groups: {sorted(dup)}")
            seen.update(names)
        for start in range(0, total, chunk_rows):
            stop = min(start + chunk_rows, total)
            columns: dict[str, np.ndarray] = {}
            for key, names in datasets:
                block = np.asarray(h5[key][start:stop], dtype=np.float64)
                for idx, name in enumerate(names):
                    columns[name] = block[:, idx]
            yield pa.table(columns)


def convert_to_parquet(
    path: Path,
    output: Path,
    split: str,
    *,
    chunk_rows: int = 250_000,
    groups: Sequence[str] = DEFAULT_GROUPS,
    compression: str = "zstd",
) -> ConversionResult:
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_name(output.name + ".part")
    writer: pq.ParquetWriter | None = None
    rows = 0
    row_groups = 0
    columns: list[str] = []
    try:
        for table in iter_blocks(path, split, chunk_rows=chunk_rows, groups=groups):
            if writer is None:
                columns = table.column_names
                writer = pq.ParquetWriter(tmp, table.schema, compression=compression)
            writer.write_table(table)
            rows += table.num_rows
            row_groups += 1
        if writer is None:
            raise LayoutError(f"split '{split}' has no rows")
        writer.close()
        writer = None
        tmp.replace(output)
    finally:
        if writer is not None:
            writer.close()
        tmp.unlink(missing_ok=True)
    log.info("hdf5 converted", extra={"rows": rows, "row_groups": row_groups, "split": split})
    return ConversionResult(rows=rows, columns=columns, row_groups=row_groups, output=output)
