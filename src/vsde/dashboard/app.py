"""Streamlit dashboard. It talks only to the read-only API (VSDE_API_URL).

Run: ``streamlit run src/vsde/dashboard/app.py``
"""

from __future__ import annotations

import os
from typing import Any

import httpx
import pandas as pd
import streamlit as st

API_URL = os.environ.get("VSDE_API_URL", "http://127.0.0.1:8000").rstrip("/")


def get(path: str, **params: Any) -> Any:
    response = httpx.get(f"{API_URL}{path}", params=params, timeout=30)
    response.raise_for_status()
    return response.json()


def runs_page() -> None:
    st.header("Pipeline runs")
    runs = get("/runs")
    if not runs:
        st.info("No runs yet. Execute `vsde run`.")
        return
    ids = [r["run_id"] for r in runs]
    run_id = st.selectbox("Run", ids, key="run_id")
    manifest = get(f"/runs/{run_id}")
    cols = st.columns(4)
    cols[0].metric("Status", manifest["status"])
    cols[1].metric("Config hash", manifest["config_hash"][:12])
    cols[2].metric("Git commit", (manifest["code"].get("git_commit") or "n/a")[:10])
    cols[3].metric("Source verified", str(manifest["source"].get("verified")))
    stages = pd.DataFrame(
        [
            {
                "stage": s["stage"],
                "duration_s": round(s["duration_s"], 3),
                **{
                    f"metric:{k}": v
                    for k, v in s["metrics"].items()
                    if isinstance(v, int | float | str)
                },
            }
            for s in manifest["stages"]
        ]
    )
    st.subheader("Stages")
    st.dataframe(stages, hide_index=True, width="stretch")

    st.subheader("Data quality")
    quality = get(f"/runs/{run_id}/quality")
    q = st.columns(3)
    q[0].metric("Rows in", f"{quality['rows_in']:,}")
    q[1].metric("Quarantined", f"{quality['rows_quarantined']:,}")
    q[2].metric("Contract status", quality["status"])
    rules = pd.DataFrame(
        [
            {k: r[k] for k in ("rule_id", "kind", "severity", "failed_rows", "passed")}
            for r in [*quality["row_rules"], *quality["table_rules"]]
        ]
    )
    st.dataframe(rules, hide_index=True, width="stretch")

    st.subheader("Lineage")
    graph = get(f"/runs/{run_id}/lineage")
    artifacts = pd.DataFrame(
        [
            {k: n.get(k) for k in ("label", "name", "path", "rows", "sha256", "fingerprint")}
            for n in graph["nodes"]
            if n["type"] == "artifact"
        ]
    )
    st.dataframe(artifacts, hide_index=True, width="stretch")
    edges = pd.DataFrame(graph["edges"])
    st.dataframe(edges, hide_index=True, width="stretch")


def experiments_page() -> None:
    st.header("Experiments")
    items = get("/experiments")
    if not items:
        st.info("No experiment results yet. Execute `vsde experiment E1`.")
        return
    st.dataframe(pd.DataFrame(items), hide_index=True, width="stretch")
    eid = st.selectbox("Experiment", [i["id"] for i in items], key="eid")
    detail = get(f"/experiments/{eid}")
    st.caption(f"Result directory: {detail['result_dir']} - {detail['experiment']['title']}")
    st.json(detail["metrics"], expanded=False)
    if detail["tables"]:
        table = st.selectbox("Table", detail["tables"], key="table")
        st.dataframe(
            pd.DataFrame(get(f"/experiments/{eid}/tables/{table}")),
            hide_index=True,
            width="stretch",
        )


def main() -> None:
    st.set_page_config(page_title="VECTOR Space Data Engineering", layout="wide")
    st.title("VECTOR Space Data Engineering")
    st.caption("Reproducible, lineage-tracked pipeline for NASA C-MAPSS (simulated turbofan data).")
    page = st.sidebar.radio("Page", ["Runs", "Experiments"], key="page")
    try:
        runs_page() if page == "Runs" else experiments_page()
    except httpx.HTTPError as exc:
        st.error(f"API not reachable at {API_URL}: {exc}")


main()
