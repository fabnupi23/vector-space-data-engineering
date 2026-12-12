"""Storage formats and analytical queries for experiment E4.

Formats: CSV, Parquet (snappy), Parquet (zstd), DuckDB native table, and - when
``VSDE_POSTGRES_DSN`` is set - a PostgreSQL heap table. File formats are queried with
DuckDB (one engine, so the comparison isolates the *format*); PostgreSQL is queried by
PostgreSQL itself and is reported as a separate system, not as a format.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import duckdb
import polars as pl

FILE_FORMATS = ("csv", "parquet_snappy", "parquet_zstd", "duckdb")
ALL_FORMATS = (*FILE_FORMATS, "postgres")
PG_TABLE = "vsde_bench_silver"

QUERIES: dict[str, str] = {
    # Full scan + aggregation over a few columns.
    "q1_aggregate": (
        "SELECT subset, split, count(*) AS n, avg(s2) AS a2, avg(s3) AS a3, avg(s4) AS a4, "
        "max(cycle) AS max_cycle FROM {t} GROUP BY subset, split ORDER BY subset, split"
    ),
    # Selective lookup of one trajectory.
    "q2_unit_lookup": (
        "SELECT cycle, s2, s11 FROM {t} WHERE subset = 'FD002' AND split = 'train' "
        "AND unit = 42 ORDER BY cycle"
    ),
    # Single-column filter + aggregate (column pruning / predicate pushdown).
    "q3_filter_single_column": "SELECT avg(s9) AS a9 FROM {t} WHERE cycle > 100",
}


def target_path(directory: Path, fmt: str) -> Path:
    ext = {
        "csv": "csv",
        "parquet_snappy": "snappy.parquet",
        "parquet_zstd": "zstd.parquet",
        "duckdb": "duckdb",
    }[fmt]
    return directory / f"silver.{ext}"


def write_format(source: Path, fmt: str, target: Path, dsn: str | None = None) -> int:
    """Materialise the Parquet ``source`` in ``fmt``. Returns bytes on disk (0 for postgres)."""
    if fmt == "postgres":
        _write_postgres(source, dsn)
        return 0
    target.unlink(missing_ok=True)
    frame = pl.read_parquet(source)
    if fmt == "csv":
        frame.write_csv(target)
    elif fmt == "parquet_snappy":
        frame.write_parquet(target, compression="snappy")
    elif fmt == "parquet_zstd":
        frame.write_parquet(target, compression="zstd", compression_level=3)
    elif fmt == "duckdb":
        with duckdb.connect(str(target)) as con:
            con.register("frame", frame.to_arrow())
            con.execute("CREATE TABLE silver AS SELECT * FROM frame")
            con.execute("CHECKPOINT")
    else:
        raise ValueError(f"unknown format '{fmt}'")
    return target.stat().st_size


def _relation(fmt: str, target: Path) -> str:
    p = target.as_posix().replace("'", "''")
    if fmt == "csv":
        return f"read_csv('{p}', header = true)"
    if fmt.startswith("parquet"):
        return f"read_parquet('{p}')"
    if fmt == "duckdb":
        return "silver"
    raise ValueError(fmt)


def run_query(fmt: str, target: Path, query: str, dsn: str | None = None) -> list[tuple[Any, ...]]:
    sql = QUERIES[query]
    if fmt == "postgres":
        return _query_postgres(sql.format(t=PG_TABLE), dsn)
    if fmt == "duckdb":
        with duckdb.connect(str(target), read_only=True) as con:
            return con.execute(sql.format(t="silver")).fetchall()
    with duckdb.connect() as con:
        return con.execute(sql.format(t=_relation(fmt, target))).fetchall()


def _require_dsn(dsn: str | None) -> str:
    if not dsn:
        raise RuntimeError("postgres format requires VSDE_POSTGRES_DSN")
    return dsn


def _write_postgres(source: Path, dsn: str | None) -> None:
    import psycopg

    frame = pl.read_parquet(source)
    pg_types = {
        pl.String: "text",
        pl.Int32: "integer",
        pl.Int16: "smallint",
        pl.Float64: "double precision",
    }
    cols = ", ".join(f"{c} {pg_types[type(t)]}" for c, t in frame.schema.items())
    buf = io.BytesIO()
    frame.write_csv(buf, include_header=False)
    with psycopg.connect(_require_dsn(dsn)) as con, con.cursor() as cur:
        cur.execute(f"DROP TABLE IF EXISTS {PG_TABLE}")
        cur.execute(f"CREATE TABLE {PG_TABLE} ({cols})")  # identifiers are constants above
        with cur.copy(f"COPY {PG_TABLE} FROM STDIN WITH (FORMAT csv)") as copy:
            copy.write(buf.getvalue())
        cur.execute(f"ANALYZE {PG_TABLE}")


def postgres_size(dsn: str | None) -> int:
    rows = _query_postgres(f"SELECT pg_total_relation_size('{PG_TABLE}')", dsn)
    return int(rows[0][0])


def _query_postgres(sql: str, dsn: str | None) -> list[tuple[Any, ...]]:
    import psycopg

    with psycopg.connect(_require_dsn(dsn)) as con, con.cursor() as cur:
        cur.execute(sql.encode())  # SQL text comes from the QUERIES constants
        return list(cur.fetchall())
