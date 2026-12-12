# Technical specifications

| Item | Specification |
|---|---|
| Language | Python >= 3.12 (developed on 3.12.0; CI 3.12 latest) |
| Core libraries (versions used for the reported results) | polars 2.2.0, duckdb 2.0.1, pyarrow 26.0.1, pandas 3.1.2, numpy 2.5.5, h5py 3.16.0, pydantic 2.14.4 |
| Interfaces | typer 0.29 CLI; FastAPI 0.168 + uvicorn; Streamlit 1.68 |
| Storage | Parquet (zstd level 3) for all pipeline artifacts; JSON manifests and reports |
| Optional | PostgreSQL 17 (E4 only), matplotlib (figures) |
| Quality gates | ruff (lint + format), mypy --strict, pytest (+ hypothesis), coverage, pip-audit |
| Packaging | `pyproject.toml` (setuptools), entry point `vsde`; Docker image (python:3.12-slim, non-root) |
| Reference workstation | Windows 11, 16 GB RAM, Lenovo LOQ (exact CPU/RAM recorded in each experiment.json) |
| CI | GitHub Actions, ubuntu-latest: quality, real-data reproducibility, Docker smoke test |
| Licence | MIT (code). Data not redistributed |

## Pipeline parameters (configs/pipeline.yaml)

| Parameter | Value | Meaning |
|---|---|---|
| conditions.op1/op2/op3 | 0 / 2 / 0 decimals | rounding that defines operating conditions |
| features.window | 30 | rolling window (cycles) |
| features.rul_cap | 125 | piecewise-linear RUL cap |
| features.cv_threshold | 1e-4 | minimum coefficient of variation per (subset, condition) for a sensor to be kept |
| contract margin | 0.10 | range-bound widening (fraction of the observed train range) |
| flatline min_run | 8 | identical consecutive values that trigger the stuck-sensor warning |
