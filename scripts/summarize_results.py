"""Render Markdown result tables from the latest executed experiment results.

Every number in the README results section and in ``scientific_publication/05`` is produced
here from ``experiments/results/<EID>/LATEST``; nothing is typed by hand.

usage: python scripts/summarize_results.py [--readme README.md] [--out DIR]
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
from pathlib import Path
from typing import Any

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "experiments" / "results"
START, END = "<!-- RESULTS:START -->", "<!-- RESULTS:END -->"


def latest(eid: str) -> Path | None:
    pointer = RESULTS / eid / "LATEST"
    if not pointer.exists():
        return None
    return RESULTS / eid / pointer.read_text(encoding="utf-8").strip()


def load(eid: str) -> tuple[Path, dict[str, Any], dict[str, Any]] | None:
    d = latest(eid)
    if d is None:
        return None
    exp = json.loads((d / "experiment.json").read_text(encoding="utf-8"))
    met = json.loads((d / "metrics.json").read_text(encoding="utf-8"))
    return d, exp, met


def fmt(v: Any, digits: int = 3) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "n/a"
    if isinstance(v, float):
        return f"{v:.{digits}f}"
    if isinstance(v, int) and not isinstance(v, bool):
        return f"{v:,}"
    return str(v)


def md_table(header: list[str], rows: list[list[Any]]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += [
        "| " + " | ".join(fmt(c) if not isinstance(c, str) else c for c in r) + " |" for r in rows
    ]
    return "\n".join(out)


# Experiments whose reported numbers are times or memory; the others measure counts or identity.
TIMING_EXPERIMENTS = {"E3", "E4", "E6", "E7"}


def src(d: Path) -> str:
    exp = json.loads((d / "experiment.json").read_text(encoding="utf-8"))
    timed = d.parent.name in TIMING_EXPERIMENTS
    power = exp.get("power")
    if power is None:
        state = "power state not recorded"
    else:
        ends = [power.get("at_start"), power.get("at_finish")]
        if any(e is None for e in ends):
            state = "no battery reported"
        elif all(e["on_ac_power"] for e in ends):
            state = "on AC power"
        else:
            state = (
                "**ON BATTERY (timings not comparable)**"
                if timed
                else "on battery; this experiment does not measure time"
            )
    load = exp.get("system_load")
    if load:
        mem = min(x["available_memory_gb"] for x in (load["at_start"], load["at_finish"]))
        tops = [p for x in (load["at_start"], load["at_finish"]) for p in x["top_other_processes"]]
        busiest = max(tops, key=lambda p: p["cpu_percent"], default=None)
        # psutil reports per-process CPU relative to ONE logical core (100% = one core busy).
        other = (
            f"{busiest['name']} at {busiest['cpu_percent']:.0f}% of one core" if busiest else "none"
        )
        state += f"; min. available RAM {mem:.1f} GB; busiest other process: {other}"
    return f"*Source: `{d.relative_to(ROOT).as_posix()}` ({state})*"


def e1() -> str:
    r = load("E1")
    if r is None:
        return "### E1 - archive audit\n\nNOT YET EXECUTED"
    d, _, m = r
    mism = "; ".join(
        f"{x['subset']} {x['split']}: documented {x['documented']}, observed {x['observed']}"
        for x in m["documented_unit_count_mismatches"]
    )
    rows = [
        ["rows parsed", m["rows_total"]],
        ["parse issues", m["parse_issues"]],
        ["lines with trailing whitespace", m["lines_with_trailing_whitespace"]],
        ["null values / duplicate keys", f"{m['null_values']} / {m['duplicate_keys']}"],
        ["rows quarantined", m["rows_quarantined_real_data"]],
        ["RUL rows", m["rul_rows"]],
        ["operating conditions (all subsets)", m["operating_conditions_total"]],
        ["unit counts differing from the readme", mism or "none"],
        ["informative sensors kept in gold", ", ".join(m["selected_sensors"])],
    ]
    return "### E1 - archive audit\n\n" + md_table(["measure", "value"], rows) + "\n\n" + src(d)


def e2() -> str:
    r = load("E2")
    if r is None:
        return "### E2 - fault detection\n\nNOT YET EXECUTED"
    d, exp, m = r
    pooled = m["pooled"]
    faults = sorted({k.split("|")[0] for k in pooled})
    dets = ["adhoc_baseline", "contract_quarantine", "contract_all"]
    rows = []
    for f in faults:
        row: list[Any] = [f]
        for det in dets:
            p = pooled[f"{f}|{det}"]
            row.append(f"{fmt(p['recall'], 4)} / {fmt(p['precision'], 4)}")
        rows.append(row)
    cfg = exp.get("config", {})
    head = (
        "### E2 - fault detection (pooled recall / precision)\n\n"
        f"Rates {cfg.get('rates')}, seeds {cfg.get('seeds')}. "
        "`contract_quarantine` = error rules only; `contract_all` = error + warning rules.\n\n"
    )
    return head + md_table(["fault", *dets], rows) + "\n\n" + src(d)


def _engine_table(m: dict[str, Any]) -> list[list[Any]]:
    wall, rss = m["median_wall_s"], m["median_delta_rss_mb"]
    sfs = sorted({int(k.split("|sf")[1]) for k in wall})
    engines = sorted({k.split("|")[0] for k in wall})
    rows = []
    for sf in sfs:
        row: list[Any] = [f"x{sf}"]
        for e in engines:
            row.append(f"{wall[f'{e}|sf{sf}']:.3f} s / {rss[f'{e}|sf{sf}']:.0f} MB")
        rows.append(row)
    return [["scale", *engines], *rows]


def e3() -> str:
    r = load("E3")
    if r is None:
        return "### E3 - processing engines\n\nNOT YET EXECUTED"
    d, _, m = r
    summary = pl.read_csv(d / "tables" / "engine_summary.csv")
    rows_by_sf = {}
    if "rows" in summary.columns:
        rows_by_sf = {
            int(a): int(b) for a, b in summary.select("scale_factor", "rows").unique().iter_rows()
        }
    table = _engine_table(m)
    header, body = table[0], table[1:]
    if rows_by_sf:
        header = ["scale", "rows", *header[1:]]
        body = [[b[0], rows_by_sf.get(int(b[0][1:]), "n/a"), *b[1:]] for b in body]
    return (
        "### E3 - processing engines (median wall time / median peak RSS increment)\n\n"
        + md_table(header, body)
        + "\n\n"
        + src(d)
    )


def _short(query: str) -> str:
    """Column label for a query id such as ``q2_unit_lookup`` (keeps wide tables readable)."""
    return query.split("_", 1)[0].upper()


def e4() -> str:
    r = load("E4")
    if r is None:
        return "### E4 - storage formats\n\nNOT YET EXECUTED"
    d, _, m = r
    w = pl.read_csv(d / "tables" / "write_summary.csv").sort("scale_factor", "format")
    q = pl.read_csv(d / "tables" / "query_summary.csv")
    queries = sorted(q.get_column("query").unique().to_list())
    rows = []
    for rec in w.iter_rows(named=True):
        row: list[Any] = [
            f"x{rec['scale_factor']}",
            rec["format"],
            f"{rec['bytes_median'] / 2**20:.1f}",
            f"{rec['wall_s_median']:.3f}",
        ]
        for qq in queries:
            v = q.filter(
                (pl.col("format") == rec["format"])
                & (pl.col("scale_factor") == rec["scale_factor"])
                & (pl.col("query") == qq)
            ).get_column("wall_s_median")
            row.append(f"{v.item():.4f}" if len(v) else "n/a")
        rows.append(row)
    note = ""
    if m.get("formats_skipped"):
        note = f"\n\nSkipped formats: {', '.join(m['formats_skipped'])}."
    return (
        "### E4 - storage formats (medians; size in MiB, times in s)\n\n"
        + md_table(
            ["scale", "format", "size MiB", "write s", *[f"{_short(x)} s" for x in queries]], rows
        )
        + "\n\n"
        + "; ".join(f"{_short(x)} = `{x}`" for x in queries)
        + "."
        + note
        + "\n\n"
        + src(d)
    )


def e5() -> str:
    r = load("E5")
    if r is None:
        return "### E5 - reproducibility\n\nNOT YET EXECUTED"
    d, _, m = r
    t = pl.read_csv(d / "tables" / "artifact_identity.csv")
    rows = [
        [
            a["artifact"],
            a["rows"],
            "yes" if a["identical_bytes"] else "no",
            "yes" if a["identical_content"] else "no",
        ]
        for a in t.iter_rows(named=True)
    ]
    head = (
        f"### E5 - reproducibility ({m['repetitions']} independent runs, platform `{m['platform']}`)\n\n"
        f"{m['artifacts_identical_bytes']}/{m['artifacts']} artifacts byte-identical, "
        f"{m['artifacts_identical_content']}/{m['artifacts']} logically identical.\n\n"
    )
    return (
        head
        + md_table(["artifact", "rows", "identical bytes", "identical content"], rows)
        + "\n\n"
        + src(d)
    )


def e6() -> str:
    r = load("E6")
    if r is None:
        return "### E6 - lineage overhead\n\nNOT YET EXECUTED"
    d, _, m = r
    s = pl.read_csv(d / "tables" / "summary.csv")
    rows = [
        [
            str(a["lineage"]).lower(),
            f"{a['wall_s_median']:.3f}",
            f"{a['wall_s_iqr']:.3f}",
            a["wall_s_n"],
        ]
        for a in s.sort("lineage").iter_rows(named=True)
    ]
    tail = f"\n\nOverhead: {m['overhead_s']:.3f} s ({m['overhead_pct']:.1f} %) of the median full-pipeline time."
    return (
        "### E6 - lineage overhead (full pipeline on the real archive)\n\n"
        + md_table(["lineage", "median s", "IQR s", "n"], rows)
        + tail
        + "\n\n"
        + src(d)
    )


def e7() -> str:
    r = load("E7")
    if r is None:
        return "### E7 - out-of-core conversion\n\nNOT YET EXECUTED"
    d, _, m = r
    s = pl.read_csv(d / "tables" / "summary.csv").sort("chunk_rows")
    rows = [
        [a["chunk_rows"], f"{a['wall_s_median']:.2f}", f"{a['delta_rss_mb_median']:.0f}"]
        for a in s.iter_rows(named=True)
    ]
    head = (
        f"### E7 - out-of-core HDF5 to Parquet ({m['input_rows']:,} rows, "
        f"{m['input_bytes'] / 2**20:.0f} MiB input; {m['data']})\n\n"
    )
    return (
        head
        + md_table(["chunk_rows", "median wall s", "median peak RSS increment MB"], rows)
        + "\n\n"
        + src(d)
    )


def e8() -> str:
    r = load("E8")
    if r is None:
        return "### E8 - N-CMAPSS ingestion\n\nNOT YET EXECUTED"
    d, _, m = r
    return (
        f"### E8 - N-CMAPSS ingestion\n\n**{m.get('status', 'see metrics')}** - {m.get('reason', '')}\n\n"
        + src(d)
    )


def fill_markers(path: Path, blocks: dict[str, str]) -> None:
    """Replace ``<!-- RESULT:EID:START -->...<!-- RESULT:EID:END -->`` with the block body
    (heading line dropped: the paper supplies its own captions)."""
    text = path.read_text(encoding="utf-8")
    for eid, block in blocks.items():
        start, end = f"<!-- RESULT:{eid}:START -->", f"<!-- RESULT:{eid}:END -->"
        if start not in text:
            continue
        body = block.split("\n", 1)[1].strip() if block.startswith("###") else block
        pre, rest = text.split(start, 1)
        _, post = rest.split(end, 1)
        text = f"{pre}{start}\n{body}\n{end}{post}"
    path.write_text(text, encoding="utf-8")


SECTIONS = {"E1": e1, "E2": e2, "E3": e3, "E4": e4, "E5": e5, "E6": e6, "E7": e7, "E8": e8}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--readme", type=Path, default=ROOT / "README.md")
    ap.add_argument(
        "--out", type=Path, default=ROOT / "scientific_publication" / "05_experimental_results"
    )
    args = ap.parse_args()
    blocks = {eid: fn() for eid, fn in SECTIONS.items()}
    tables = args.out / "tables"
    figures = args.out / "figures"
    tables.mkdir(parents=True, exist_ok=True)
    figures.mkdir(parents=True, exist_ok=True)
    for eid, text in blocks.items():
        (tables / f"{eid}.md").write_text(text + "\n", encoding="utf-8")
        d = latest(eid)
        if d is not None:
            for csv in (d / "tables").glob("*.csv"):
                shutil.copy2(csv, tables / f"{eid}_{csv.name}")
            for png in (d / "figures").glob("*.png"):
                shutil.copy2(png, figures / png.name)
    paper_dir = ROOT / "scientific_publication" / "06_scientific_paper"
    for paper in sorted(paper_dir.glob("scientific_paper_*.md")):
        fill_markers(paper, blocks)
    body = "\n\n".join(blocks.values())
    readme = args.readme.read_text(encoding="utf-8")
    if START in readme and END in readme:
        pre, rest = readme.split(START, 1)
        _, post = rest.split(END, 1)
        args.readme.write_text(f"{pre}{START}\n{body}\n{END}{post}", encoding="utf-8")
    print(f"wrote {len(blocks)} result blocks to {tables} and {args.readme.name}")


if __name__ == "__main__":
    main()
