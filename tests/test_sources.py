from __future__ import annotations

import hashlib
import io
import zipfile
from pathlib import Path
from typing import Any

import h5py
import numpy as np
import polars as pl
import pytest

from vsde.schema import BRONZE_SCHEMA, SENSORS
from vsde.sources import cmapss, download, ncmapss
from vsde.sources.registry import SourceSpec, load_sources

PROJECT = Path(__file__).resolve().parents[1]


def test_parser_handles_trailing_whitespace_and_reports_bad_lines() -> None:
    good = " ".join(["1", "1"] + ["0.5"] * 24) + "  "
    text = "\n".join([good, "1 2 3", "", good.replace("0.5", "x", 1)]) + "\n"
    values, lines, stats = cmapss.parse_text(text, "train_FD001.txt")
    assert values.shape == (1, 26)
    assert lines.tolist() == [1]
    assert stats.trailing_whitespace_lines == 2
    assert stats.blank_lines == 1
    assert [(i.line, i.kind) for i in stats.issues] == [(2, "field_count"), (4, "non_numeric")]


def test_read_all_schema_and_counts(synthetic_archive: Path) -> None:
    bronze, rul, stats = cmapss.read_all(synthetic_archive)
    assert dict(bronze.schema) == BRONZE_SCHEMA
    assert len(stats) == 8
    assert all(s.issues == [] for s in stats)
    assert sorted(s.source_file for s in stats)[0] == "test_FD001.txt"  # named even without issues
    assert bronze.group_by("subset", "split").agg(pl.col("unit").n_unique()).height == 8
    test_units = bronze.filter(pl.col("split") == "test").select("subset", "unit").unique()
    assert test_units.height == rul.height
    assert bronze.filter(pl.col("source_line") == 1).height == 8


def test_member_name_rejects_unknown() -> None:
    with pytest.raises(ValueError, match="unknown"):
        cmapss.member_name("FD009", "train")
    with pytest.raises(ValueError, match="unknown"):
        cmapss.read_rul(Path("x.zip"), "FD009")


def test_fractional_key_is_reported_not_truncated() -> None:
    line = " ".join(["1.5", "1"] + ["0.5"] * 24)
    values, _, stats = cmapss.parse_text(line, "f")
    assert values.shape == (0, 26)
    assert [i.kind for i in stats.issues] == ["non_integer_key"]


def test_sensor_metadata_is_complete() -> None:
    assert len(SENSORS) == 21
    assert SENSORS[0].symbol == "T2"
    assert SENSORS[-1].symbol == "W32"
    assert {s.mapping for s in SENSORS} == {"assumed-positional"}


def test_source_registry_loads_and_pins_cmapss() -> None:
    specs = load_sources(PROJECT / "configs" / "sources.yaml")
    assert specs["cmapss"].pinned
    assert not specs["ncmapss"].pinned
    assert specs["cmapss"].redistribute is False


def _spec(data: bytes, **over: Any) -> SourceSpec:
    base = {
        "name": "demo",
        "title": "t",
        "publisher": "p",
        "landing_page": "https://example.org",
        "url": "https://example.org/demo.zip",
        "filename": "demo.zip",
        "size_bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "license": "l",
        "redistribute": False,
        "nature": "n",
        "citation": "c",
        "verified_on": "2026-12-11",
    }
    base.update(over)
    return SourceSpec(**base)


class _FakeResponse(io.BytesIO):
    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


def test_fetch_downloads_verifies_and_reuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = b"payload" * 1000
    calls = []

    def fake_urlopen(request: Any, timeout: float) -> _FakeResponse:
        calls.append(request.full_url)
        return _FakeResponse(data)

    monkeypatch.setattr(download.urllib.request, "urlopen", fake_urlopen)
    first = download.fetch(_spec(data), tmp_path)
    assert first.downloaded and first.path.read_bytes() == data
    second = download.fetch(_spec(data), tmp_path)
    assert not second.downloaded
    assert len(calls) == 1
    assert not list(tmp_path.rglob("*.part"))


def test_fetch_rejects_corrupt_download(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data = b"payload"
    monkeypatch.setattr(
        download.urllib.request, "urlopen", lambda r, timeout: _FakeResponse(b"tampered")
    )
    with pytest.raises(download.IntegrityError):
        download.fetch(_spec(data, size_bytes=None), tmp_path, allow_unpinned=True)
    with pytest.raises(download.IntegrityError):
        download.fetch(_spec(data), tmp_path)
    assert not list(tmp_path.rglob("*"))[1:]  # only the (empty) source directory remains


def test_fetch_refuses_unpinned_and_plain_http(tmp_path: Path) -> None:
    with pytest.raises(download.UnpinnedSourceError):
        download.fetch(_spec(b"x", sha256=None), tmp_path)
    with pytest.raises(ValueError, match="https"):
        download.fetch(_spec(b"x", url="http://example.org/x.zip"), tmp_path)


def test_verify_detects_tampering(tmp_path: Path) -> None:
    spec = _spec(b"abc")
    path = tmp_path / "demo.zip"
    path.write_bytes(b"abd")
    with pytest.raises(download.IntegrityError, match="sha256"):
        download.verify(path, spec)
    path.write_bytes(b"abcd")
    with pytest.raises(download.IntegrityError, match="size"):
        download.verify(path, spec)


def _h5(path: Path, rows: int, *, broken: str | None = None) -> Path:
    rng = np.random.default_rng(0)
    layout = {"A": 2, "W": 3, "X_s": 4, "X_v": 2, "T": 2, "Y": 1}
    with h5py.File(path, "w") as h5:
        for g, n in layout.items():
            names = [f"{g}{i}".encode() for i in range(n)]
            if broken == "names" and g == "W":
                names = names[:-1]
            h5.create_dataset(f"{g}_var", data=np.array(names))
            r = rows - 1 if broken == "rows" and g == "Y" else rows
            h5.create_dataset(f"{g}_dev", data=rng.standard_normal((r, n)))
    return path


def test_ncmapss_chunked_conversion_preserves_values(tmp_path: Path) -> None:
    src = _h5(tmp_path / "f.h5", 1003)
    out = tmp_path / "out.parquet"
    result = ncmapss.convert_to_parquet(src, out, "dev", chunk_rows=100)
    assert result.rows == 1003
    assert result.row_groups == 11
    table = pl.read_parquet(out)
    with h5py.File(src) as h5:
        np.testing.assert_array_equal(
            table.select("X_s0", "X_s3").to_numpy(), h5["X_s_dev"][:, [0, 3]]
        )
    assert table.columns[:2] == ["A0", "A1"]


@pytest.mark.parametrize("broken", ["names", "rows"])
def test_ncmapss_layout_errors(tmp_path: Path, broken: str) -> None:
    src = _h5(tmp_path / "bad.h5", 50, broken=broken)
    with pytest.raises(ncmapss.LayoutError):
        ncmapss.convert_to_parquet(src, tmp_path / "o.parquet", "dev")
    assert not (tmp_path / "o.parquet").exists()
    assert not (tmp_path / "o.parquet.part").exists()


def test_ncmapss_missing_split_and_bad_chunk(tmp_path: Path) -> None:
    src = _h5(tmp_path / "f.h5", 10)
    with pytest.raises(ncmapss.LayoutError, match="missing"):
        ncmapss.convert_to_parquet(src, tmp_path / "o.parquet", "test")
    with pytest.raises(ValueError, match="positive"):
        list(ncmapss.iter_blocks(src, "dev", chunk_rows=0))


def test_synthetic_archive_is_labelled(synthetic_archive: Path) -> None:
    with zipfile.ZipFile(synthetic_archive) as zf:
        assert "SYNTHETIC" in zf.read("readme.txt").decode()
