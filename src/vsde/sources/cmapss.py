"""Parser for the original C-MAPSS archive (``CMAPSSData.zip``).

The text files are whitespace-separated with 26 numeric fields and *trailing spaces* on
every line. A naive ``read_csv(sep=" ")`` therefore yields 28 columns, the last two empty.
This parser tokenises on runs of whitespace, keeps the original line number of every row
(``source_line``) for traceability, and reports - instead of silently dropping - any line
that does not have exactly 26 numeric tokens.
"""

from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import polars as pl

from vsde.schema import BRONZE_SCHEMA, RAW_COLUMNS, RUL_SCHEMA, SPLITS, SUBSETS

N_FIELDS = len(RAW_COLUMNS)


@dataclass(frozen=True, slots=True)
class ParseIssue:
    source_file: str
    line: int
    kind: str
    detail: str


@dataclass(slots=True)
class ParseStats:
    source_file: str = ""
    lines: int = 0
    rows: int = 0
    trailing_whitespace_lines: int = 0
    blank_lines: int = 0
    issues: list[ParseIssue] = field(default_factory=list)


def member_name(subset: str, split: str) -> str:
    if subset not in SUBSETS or split not in SPLITS:
        raise ValueError(f"unknown subset/split: {subset}/{split}")
    return f"{split}_{subset}.txt"


def parse_text(text: str, source_file: str) -> tuple[np.ndarray, np.ndarray, ParseStats]:
    """Tokenise one C-MAPSS text file. Returns (values[n, 26], line_numbers[n], stats)."""
    stats = ParseStats(source_file=source_file)
    rows: list[list[float]] = []
    line_numbers: list[int] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        stats.lines += 1
        if line != line.rstrip():
            stats.trailing_whitespace_lines += 1
        tokens = line.split()
        if not tokens:
            stats.blank_lines += 1
            continue
        if len(tokens) != N_FIELDS:
            stats.issues.append(
                ParseIssue(source_file, lineno, "field_count", f"{len(tokens)} != {N_FIELDS}")
            )
            continue
        try:
            values = [float(t) for t in tokens]
        except ValueError as exc:
            stats.issues.append(ParseIssue(source_file, lineno, "non_numeric", str(exc)))
            continue
        if not (values[0].is_integer() and values[1].is_integer()):
            stats.issues.append(
                ParseIssue(
                    source_file, lineno, "non_integer_key", f"unit={tokens[0]} cycle={tokens[1]}"
                )
            )
            continue
        rows.append(values)
        line_numbers.append(lineno)
    stats.rows = len(rows)
    matrix = np.asarray(rows, dtype=np.float64).reshape(-1, N_FIELDS)
    return matrix, np.asarray(line_numbers, dtype=np.int32), stats


def frame_from_values(
    values: np.ndarray, line_numbers: np.ndarray, *, subset: str, split: str, source_file: str
) -> pl.DataFrame:
    data: dict[str, object] = {
        "subset": [subset] * len(line_numbers),
        "split": [split] * len(line_numbers),
        "source_file": [source_file] * len(line_numbers),
        "source_line": line_numbers,
    }
    for idx, name in enumerate(RAW_COLUMNS):
        data[name] = values[:, idx]
    frame = pl.DataFrame(data)
    # unit/cycle are checked to be integral in parse_text (non_integer_key issue).
    return frame.with_columns(
        pl.col("unit").cast(pl.Int32),
        pl.col("cycle").cast(pl.Int32),
    ).select([pl.col(c).cast(t) for c, t in BRONZE_SCHEMA.items()])


def read_split(archive: Path, subset: str, split: str) -> tuple[pl.DataFrame, ParseStats]:
    name = member_name(subset, split)
    with zipfile.ZipFile(archive) as zf:
        text = zf.read(name).decode("ascii")
    values, lines, stats = parse_text(text, name)
    return frame_from_values(values, lines, subset=subset, split=split, source_file=name), stats


def read_rul(archive: Path, subset: str) -> pl.DataFrame:
    """Ground-truth RUL at the last observed cycle of each *test* unit (one value per line)."""
    if subset not in SUBSETS:
        raise ValueError(f"unknown subset: {subset}")
    with zipfile.ZipFile(archive) as zf:
        text = zf.read(f"RUL_{subset}.txt").decode("ascii")
    values = [int(tok) for tok in text.split()]
    return pl.DataFrame(
        {
            "subset": [subset] * len(values),
            "unit": list(range(1, len(values) + 1)),
            "rul_at_last_cycle": values,
        },
        schema=RUL_SCHEMA,
    )


def read_all(
    archive: Path, subsets: tuple[str, ...] = SUBSETS
) -> tuple[pl.DataFrame, pl.DataFrame, list[ParseStats]]:
    frames: list[pl.DataFrame] = []
    stats: list[ParseStats] = []
    for subset in subsets:
        for split in SPLITS:
            frame, st = read_split(archive, subset, split)
            frames.append(frame)
            stats.append(st)
    rul = pl.concat([read_rul(archive, s) for s in subsets])
    return pl.concat(frames), rul, stats
