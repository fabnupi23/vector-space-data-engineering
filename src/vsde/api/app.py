"""Read-only HTTP API over pipeline runs and experiment results.

Design notes
* Read-only by construction: no endpoint writes, deletes or triggers a run, so the API
  needs no authentication when bound to localhost. Do not expose it publicly without a
  reverse proxy that adds authentication.
* Every path parameter is validated against a strict pattern before it touches the file
  system, and resolved paths must stay inside the configured directories (no traversal).
"""

import csv
import json
import re
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException, Query
from fastapi import Path as PathParam

from vsde import __version__
from vsde.lineage.manifest import MANIFEST_NAME, RUN_ID_PATTERN, RunManifest, lineage_graph
from vsde.settings import Settings, get_settings

EID_PATTERN = r"^E[0-9]{1,2}$"
TABLE_PATTERN = r"^[a-z0-9_]{1,64}$"
RunId = Annotated[str, PathParam(pattern=RUN_ID_PATTERN)]
ExperimentId = Annotated[str, PathParam(pattern=EID_PATTERN)]
TableName = Annotated[str, PathParam(pattern=TABLE_PATTERN)]


def _inside(base: Path, candidate: Path) -> Path:
    resolved = candidate.resolve()
    if not resolved.is_relative_to(base.resolve()):
        raise HTTPException(status_code=400, detail="invalid path")
    return resolved


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="not found") from exc


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    runs_dir = cfg.runs_dir
    results_dir = cfg.results_dir
    app = FastAPI(
        title="VECTOR Space Data Engineering API",
        version=__version__,
        description=(
            "Read-only access to pipeline runs, data-quality reports, lineage and "
            "experiment results."
        ),
    )

    def run_dir(run_id: str) -> Path:
        path = _inside(runs_dir, runs_dir / run_id)
        if not (path / MANIFEST_NAME).is_file():
            raise HTTPException(status_code=404, detail="run not found")
        return path

    def latest_result(eid: str) -> Path:
        latest = results_dir / eid / "LATEST"
        if not latest.is_file():
            raise HTTPException(status_code=404, detail="experiment has no results")
        name = latest.read_text(encoding="utf-8").strip()
        if not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z", name):
            raise HTTPException(status_code=500, detail="corrupt LATEST pointer")
        return _inside(results_dir, results_dir / eid / name)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/runs")
    def list_runs(limit: Annotated[int, Query(ge=1, le=200)] = 50) -> list[dict[str, Any]]:
        if not runs_dir.is_dir():
            return []
        out: list[dict[str, Any]] = []
        for path in sorted(runs_dir.iterdir(), reverse=True):
            if not re.fullmatch(RUN_ID_PATTERN, path.name) or not (path / MANIFEST_NAME).is_file():
                continue
            m = RunManifest.read(path)
            out.append(
                {
                    "run_id": m.run_id,
                    "pipeline": m.pipeline,
                    "status": m.status,
                    "created_at": m.created_at,
                    "config_hash": m.config_hash,
                    "git_commit": m.code.get("git_commit"),
                    "stages": [{"stage": s.stage, "duration_s": s.duration_s} for s in m.stages],
                }
            )
            if len(out) >= limit:
                break
        return out

    @app.get("/runs/{run_id}")
    def get_run(run_id: RunId) -> dict[str, Any]:
        return RunManifest.read(run_dir(run_id)).model_dump(mode="json")

    @app.get("/runs/{run_id}/quality")
    def get_quality(run_id: RunId) -> Any:
        return _read_json(run_dir(run_id) / "quality_report.json")

    @app.get("/runs/{run_id}/lineage")
    def get_lineage(run_id: RunId) -> dict[str, Any]:
        return lineage_graph(RunManifest.read(run_dir(run_id)))

    @app.get("/experiments")
    def list_experiments() -> list[dict[str, Any]]:
        if not results_dir.is_dir():
            return []
        out = []
        for eid_dir in sorted(results_dir.iterdir()):
            if not re.fullmatch(EID_PATTERN, eid_dir.name) or not (eid_dir / "LATEST").is_file():
                continue
            meta = _read_json(latest_result(eid_dir.name) / "experiment.json")
            out.append({k: meta.get(k) for k in ("id", "title", "status", "finished_at", "note")})
        return out

    @app.get("/experiments/{eid}")
    def get_experiment(eid: ExperimentId) -> dict[str, Any]:
        root = latest_result(eid)
        tables = sorted(p.stem for p in (root / "tables").glob("*.csv"))
        return {
            "result_dir": root.name,
            "experiment": _read_json(root / "experiment.json"),
            "metrics": _read_json(root / "metrics.json"),
            "tables": tables,
        }

    @app.get("/experiments/{eid}/tables/{table}")
    def get_table(
        eid: ExperimentId, table: TableName, limit: Annotated[int, Query(ge=1, le=5000)] = 1000
    ) -> list[dict[str, str]]:
        path = _inside(results_dir, latest_result(eid) / "tables" / f"{table}.csv")
        if not path.is_file():
            raise HTTPException(status_code=404, detail="table not found")
        with path.open(encoding="utf-8", newline="") as fh:
            rows = []
            for i, row in enumerate(csv.DictReader(fh)):
                if i >= limit:
                    break
                rows.append(row)
        return rows

    return app
