"""Run manifests: the provenance record written next to every pipeline run.

A manifest answers, for every artifact of a run: which inputs (by hash) produced it, with
which configuration (by hash), which code version and which library versions - and what
its own byte hash and logical fingerprint are. The lineage graph served by the API is
derived from these records; nothing else is needed to audit or reproduce a run.
"""

from __future__ import annotations

import json
import platform
import subprocess
import sys
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from vsde import __version__

MANIFEST_NAME = "manifest.json"
RUN_ID_PATTERN = r"^[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}(-[0-9]+)?$"
_TRACKED_PACKAGES = ("polars", "duckdb", "pyarrow", "pandas", "numpy", "h5py", "pydantic")


class ArtifactRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    path: str
    sha256: str | None = None
    fingerprint: str | None = None
    rows: int | None = None
    bytes: int | None = None


class StageRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    stage: str
    started_at: datetime
    finished_at: datetime
    duration_s: float
    inputs: list[ArtifactRef] = Field(default_factory=list)
    outputs: list[ArtifactRef] = Field(default_factory=list)
    params: dict[str, Any] = Field(default_factory=dict)
    metrics: dict[str, Any] = Field(default_factory=dict)


class RunManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: int = 1
    run_id: str = Field(pattern=RUN_ID_PATTERN)
    pipeline: str
    status: str = "running"
    created_at: datetime
    finished_at: datetime | None = None
    config: dict[str, Any]
    config_hash: str
    code: dict[str, Any]
    environment: dict[str, Any]
    source: dict[str, Any]
    lineage_enabled: bool = True
    stages: list[StageRecord] = Field(default_factory=list)
    error: str | None = None

    def write(self, run_dir: Path) -> Path:
        path = run_dir / MANIFEST_NAME
        tmp = path.with_suffix(".tmp")
        tmp.write_text(self.model_dump_json(indent=2), encoding="utf-8")
        tmp.replace(path)
        return path

    @classmethod
    def read(cls, run_dir: Path) -> RunManifest:
        return cls.model_validate_json((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))


def new_run_id(config_hash: str, now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    return f"{now:%Y%m%dT%H%M%SZ}-{config_hash[:8]}"


def code_version(repo_dir: Path | None = None) -> dict[str, Any]:
    info: dict[str, Any] = {"package_version": __version__, "git_commit": None, "git_dirty": None}
    cwd = repo_dir or Path.cwd()
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"],  # noqa: S607 - fixed argv, no shell
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        ).stdout.strip()
        dirty = subprocess.run(
            # Experiment outputs are versioned too; writing them must not mark the code dirty.
            [  # noqa: S607
                "git",
                "status",
                "--porcelain",
                "--untracked-files=no",
                "--",
                ".",
                ":(exclude)experiments/results",
            ],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        ).stdout.strip()
        info["git_commit"] = commit
        info["git_dirty"] = bool(dirty)
    except (OSError, subprocess.SubprocessError):
        pass
    return info


def environment() -> dict[str, Any]:
    versions: dict[str, str | None] = {}
    for pkg in _TRACKED_PACKAGES:
        try:
            versions[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            versions[pkg] = None
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "machine": platform.machine(),
        "packages": versions,
    }


def lineage_graph(manifest: RunManifest) -> dict[str, list[dict[str, Any]]]:
    """Bipartite artifact/stage graph derived from a manifest."""
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []
    for stage in manifest.stages:
        stage_id = f"stage:{stage.stage}"
        nodes[stage_id] = {"id": stage_id, "type": "stage", "label": stage.stage}
        for ref in stage.inputs:
            art_id = f"artifact:{ref.name}"
            nodes.setdefault(art_id, {"id": art_id, "type": "artifact", **ref.model_dump()})
            edges.append({"from": art_id, "to": stage_id})
        for ref in stage.outputs:
            art_id = f"artifact:{ref.name}"
            nodes[art_id] = {"id": art_id, "type": "artifact", **ref.model_dump()}
            edges.append({"from": stage_id, "to": art_id})
    return {"nodes": list(nodes.values()), "edges": edges}


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True, default=str), encoding="utf-8")
