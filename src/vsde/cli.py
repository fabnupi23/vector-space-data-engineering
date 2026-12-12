"""Command-line interface (``vsde``). Output is ASCII-only so it works in cp1252 consoles."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from vsde.logging_setup import configure_logging
from vsde.settings import get_settings

app = typer.Typer(add_completion=False, no_args_is_help=True, help="VECTOR Space Data Engineering")
contract_app = typer.Typer(no_args_is_help=True, help="Data contract utilities")
app.add_typer(contract_app, name="contract")

SOURCES_FILE = Path("configs/sources.yaml")
PIPELINE_FILE = Path("configs/pipeline.yaml")


@app.callback()
def _main() -> None:
    s = get_settings()
    configure_logging(s.log_level, json_output=s.log_json)


@app.command()
def sources() -> None:
    """List pinned data sources and whether they are present locally."""
    from vsde.sources.registry import load_sources

    raw = get_settings().raw_dir
    for spec in load_sources(SOURCES_FILE).values():
        present = spec.local_path(raw).exists()
        typer.echo(f"{spec.name:10s} pinned={spec.pinned!s:5s} present={present!s:5s} {spec.title}")
        if spec.status:
            typer.echo(f"{'':10s} status: {spec.status}")


@app.command()
def download(name: Annotated[str, typer.Argument(help="source name")] = "cmapss") -> None:
    """Download a pinned source and verify its size and SHA-256."""
    from vsde.sources.download import fetch
    from vsde.sources.registry import load_sources

    specs = load_sources(SOURCES_FILE)
    if name not in specs:
        raise typer.BadParameter(f"unknown source '{name}'; known: {sorted(specs)}")
    result = fetch(specs[name], get_settings().raw_dir)
    typer.echo(f"OK {result.path} sha256={result.sha256} downloaded={result.downloaded}")


@contract_app.command("profile")
def contract_profile(
    output: Path = Path("configs/contracts/cmapss_bounds.yaml"),
    margin: float = 0.10,
) -> None:
    """Profile per-subset range bounds from the TRAINING split of the pinned archive."""
    from vsde.quality.profile import profile_bounds, write_bounds
    from vsde.sources import cmapss
    from vsde.sources.download import verify
    from vsde.sources.registry import load_sources

    spec = load_sources(SOURCES_FILE)["cmapss"]
    archive = spec.local_path(get_settings().raw_dir)
    digest = verify(archive, spec)
    bronze, _, _ = cmapss.read_all(archive)
    bounds = profile_bounds(
        bronze,
        margin_fraction=margin,
        provenance={"source": spec.name, "sha256": digest, "split": "train"},
    )
    write_bounds(bounds, output)
    typer.echo(f"OK wrote {output}")


@app.command()
def run(
    config: Path = PIPELINE_FILE,
    archive: Annotated[Path | None, typer.Option(help="override archive (unverified)")] = None,
    no_lineage: bool = False,
) -> None:
    """Run the pipeline and write runs/<run_id>/."""
    from vsde.pipeline.config import load_pipeline_config
    from vsde.pipeline.run import run_pipeline
    from vsde.sources.registry import load_sources

    settings = get_settings()
    cfg = load_pipeline_config(config)
    spec = load_sources(SOURCES_FILE)[cfg.source]
    path = archive or spec.local_path(settings.raw_dir)
    summary = run_pipeline(
        cfg,
        archive=path,
        runs_dir=settings.runs_dir,
        source=None if archive else spec,
        lineage=not no_lineage,
    )
    typer.echo(
        json.dumps(
            {
                "run_id": summary.run_id,
                "status": summary.status,
                "rows": summary.rows,
                "duration_s": round(summary.duration_s, 3),
                "run_dir": str(summary.run_dir),
            },
            indent=2,
        )
    )
    if summary.status != "succeeded":
        raise typer.Exit(code=1)


@app.command()
def demo(directory: Path = Path("data/synthetic")) -> None:
    """Run the pipeline on a SYNTHETIC archive (no download needed). Not engine data."""
    import yaml

    from vsde.pipeline.config import load_pipeline_config
    from vsde.pipeline.run import run_pipeline
    from vsde.quality.profile import profile_bounds, write_bounds
    from vsde.sources import cmapss
    from vsde.synthetic import build_archive

    archive = build_archive(directory / "CMAPSSData.synthetic.zip")
    bronze, _, _ = cmapss.read_all(archive)
    bounds_path = directory / "bounds.yaml"
    write_bounds(
        profile_bounds(
            bronze, margin_fraction=0.10, provenance={"source": "synthetic", "split": "train"}
        ),
        bounds_path,
    )
    cfg = load_pipeline_config(PIPELINE_FILE).model_dump(mode="json")
    cfg.update(name="synthetic-demo", bounds=bounds_path.as_posix())
    cfg_path = directory / "pipeline.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    summary = run_pipeline(
        load_pipeline_config(cfg_path),
        archive=archive,
        runs_dir=get_settings().runs_dir,
        source=None,
    )
    typer.echo(
        f"OK synthetic demo run {summary.run_id} status={summary.status} rows={summary.rows}"
    )
    if summary.status != "succeeded":
        raise typer.Exit(code=1)


@app.command()
def experiment(
    eid: Annotated[str, typer.Argument(help="experiment id, e.g. E2")],
    config: Annotated[Path | None, typer.Option(help="experiment YAML")] = None,
) -> None:
    """Run one experiment (E1-E8) and write experiments/results/<EID>/<timestamp>/."""
    from vsde.experiments.common import load_experiment_config
    from vsde.experiments.suite import EXPERIMENTS, Paths

    eid = eid.upper()
    if eid not in EXPERIMENTS:
        raise typer.BadParameter(f"unknown experiment '{eid}'; known: {sorted(EXPERIMENTS)}")
    path = config or next(Path("configs/experiments").glob(f"{eid.lower()}_*.yaml"))
    cfg = load_experiment_config(path)
    if cfg["id"] != eid:
        raise typer.BadParameter(f"{path} is for {cfg['id']}, not {eid}")
    s = get_settings()
    out = EXPERIMENTS[eid](cfg, Paths(Path.cwd(), s.raw_dir, s.results_dir))
    typer.echo(f"OK {eid} -> {out}")


@app.command()
def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Serve the read-only API over runs/ and experiments/results/."""
    import uvicorn

    from vsde.api.app import create_app

    uvicorn.run(create_app(), host=host, port=port)


if __name__ == "__main__":  # pragma: no cover
    app()
