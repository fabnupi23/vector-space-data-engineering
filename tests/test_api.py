from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vsde.api.app import create_app
from vsde.pipeline.run import RunSummary
from vsde.settings import Settings


@pytest.fixture()
def client(reference_run: RunSummary, tmp_path: Path) -> TestClient:
    results = tmp_path / "results"
    root = results / "E9" / "20261212T000000Z"
    (root / "tables").mkdir(parents=True)
    (root / "experiment.json").write_text(
        json.dumps({"id": "E9", "title": "demo", "status": "completed"})
    )
    (root / "metrics.json").write_text(json.dumps({"answer": 42}))
    (root / "tables" / "summary.csv").write_text("a,b\n1,2\n3,4\n")
    (results / "E9" / "LATEST").write_text("20261212T000000Z\n")
    (results / "E8").mkdir()  # no LATEST -> ignored
    settings = Settings(runs_dir=reference_run.run_dir.parent, results_dir=results)
    return TestClient(create_app(settings))


def test_health(client: TestClient) -> None:
    assert client.get("/health").json()["status"] == "ok"


def test_runs_endpoints(client: TestClient, reference_run: RunSummary) -> None:
    runs = client.get("/runs").json()
    assert reference_run.run_id in [r["run_id"] for r in runs]
    run = client.get(f"/runs/{reference_run.run_id}").json()
    assert run["status"] == "succeeded"
    quality = client.get(f"/runs/{reference_run.run_id}/quality").json()
    assert quality["rows_quarantined"] == 0
    graph = client.get(f"/runs/{reference_run.run_id}/lineage").json()
    assert any(n["id"] == "artifact:gold" for n in graph["nodes"])


@pytest.mark.parametrize("run_id", ["..", "..%2F..%2Fetc", "20261212T000000Z-zzzzzzzz", "x"])
def test_invalid_run_ids_rejected(client: TestClient, run_id: str) -> None:
    assert client.get(f"/runs/{run_id}").status_code in (404, 422)


def test_unknown_run_is_404(client: TestClient) -> None:
    assert client.get("/runs/20200101T000000Z-00000000").status_code == 404


def test_experiment_endpoints(client: TestClient) -> None:
    items = client.get("/experiments").json()
    assert [i["id"] for i in items] == ["E9"]
    detail = client.get("/experiments/E9").json()
    assert detail["metrics"] == {"answer": 42}
    assert detail["tables"] == ["summary"]
    assert client.get("/experiments/E9/tables/summary", params={"limit": 1}).json() == [
        {"a": "1", "b": "2"}
    ]
    assert client.get("/experiments/E9/tables/missing").status_code == 404
    assert client.get("/experiments/E8").status_code == 404
    assert client.get("/experiments/E9/tables/..%2Fexperiment").status_code in (404, 422)
    assert client.get("/experiments/X1").status_code == 422


def test_corrupt_latest_pointer(client: TestClient, tmp_path: Path) -> None:
    (tmp_path / "results" / "E9" / "LATEST").write_text("../../etc\n")
    assert client.get("/experiments/E9").status_code == 500


def test_empty_directories(tmp_path: Path) -> None:
    c = TestClient(create_app(Settings(runs_dir=tmp_path / "none", results_dir=tmp_path / "none2")))
    assert c.get("/runs").json() == []
    assert c.get("/experiments").json() == []
