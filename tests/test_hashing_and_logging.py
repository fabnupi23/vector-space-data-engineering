from __future__ import annotations

import io
import json
import logging
from pathlib import Path

import polars as pl
import pytest

from vsde.hashing import canonical_json, config_hash, frame_fingerprint, sha256_bytes, sha256_file
from vsde.logging_setup import JsonFormatter, KeyValueFormatter, configure_logging


def _frame() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "s": ["a", None, "c"],
            "i": [1, 2, None],
            "f": [0.5, None, -1.25],
            "b": [True, False, None],
        }
    )


def test_sha256_file_matches_bytes(tmp_path: Path) -> None:
    path = tmp_path / "x.bin"
    path.write_bytes(b"vector" * 100_000)
    assert sha256_file(path) == sha256_bytes(b"vector" * 100_000)


def test_config_hash_is_order_independent() -> None:
    assert config_hash({"a": 1, "b": [1, 2]}) == config_hash({"b": [1, 2], "a": 1})
    assert canonical_json({"b": 1, "a": 2}) == b'{"a":2,"b":1}'


def test_fingerprint_is_storage_format_independent(tmp_path: Path) -> None:
    frame = _frame()
    frame.write_parquet(tmp_path / "f.parquet", compression="zstd")
    frame.write_ipc(tmp_path / "f.arrow")
    assert frame_fingerprint(pl.read_parquet(tmp_path / "f.parquet")) == frame_fingerprint(frame)
    assert frame_fingerprint(pl.read_ipc(tmp_path / "f.arrow")) == frame_fingerprint(frame)


def test_fingerprint_detects_value_order_and_null_changes() -> None:
    base = frame_fingerprint(_frame())
    assert frame_fingerprint(_frame().with_columns(pl.lit(0.5).alias("f"))) != base
    assert frame_fingerprint(_frame().reverse()) != base
    assert frame_fingerprint(_frame().rename({"s": "t"})) != base
    # A null and a zero must not collide.
    a = pl.DataFrame({"x": [None, 1.0]})
    b = pl.DataFrame({"x": [0.0, 1.0]})
    assert frame_fingerprint(a) != frame_fingerprint(b)


def test_fingerprint_supports_list_columns() -> None:
    a = pl.DataFrame({"rules": [["a", "b"], [], None]})
    b = pl.DataFrame({"rules": [["a"], [], None]})
    assert frame_fingerprint(a) != frame_fingerprint(b)
    assert frame_fingerprint(a) == frame_fingerprint(a.clone())


def test_fingerprint_normalises_negative_zero_and_int_widths() -> None:
    assert frame_fingerprint(pl.DataFrame({"x": [-0.0]})) == frame_fingerprint(
        pl.DataFrame({"x": [0.0]})
    )
    i32 = pl.DataFrame({"x": pl.Series([1, 2], dtype=pl.Int32)})
    i64 = pl.DataFrame({"x": pl.Series([1, 2], dtype=pl.Int64)})
    assert frame_fingerprint(i32) == frame_fingerprint(i64)


def test_json_formatter_includes_extra_fields() -> None:
    record = logging.LogRecord("vsde.test", logging.INFO, __file__, 1, "hello %s", ("x",), None)
    record.stage = "gold"
    payload = json.loads(JsonFormatter().format(record))
    assert payload["msg"] == "hello x"
    assert payload["stage"] == "gold"
    assert payload["level"] == "INFO"


def test_configure_logging_emits_extra_at_info(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO", json_output=True)
    logging.getLogger("vsde.test").info("stage finished", extra={"stage": "ingest", "rows": 3})
    line = capsys.readouterr().err.strip().splitlines()[-1]
    assert json.loads(line)["rows"] == 3
    configure_logging("DEBUG", json_output=False)
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(KeyValueFormatter("%(message)s"))
    log = logging.getLogger("vsde.kv")
    log.addHandler(handler)
    log.warning("done", extra={"run": "r1"})
    log.removeHandler(handler)
    assert "done run=r1" in stream.getvalue()
