# vector-space-data-engineering

[![CI](https://github.com/fabnupi23/vector-space-data-engineering/actions/workflows/ci.yml/badge.svg)](https://github.com/fabnupi23/vector-space-data-engineering/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![License](https://img.shields.io/badge/license-MIT-green)

**A reproducible data engineering pipeline for aerospace-related time series: data quality, traceability and processing trade-offs on NASA C-MAPSS.**

Project 1 of [VECTOR SPACE AI LAB](https://github.com/fabnupi23/VECTOR-SPACE-AI-LAB), an independent research initiative. *Not affiliated with, endorsed or sponsored by NASA or any other organization.* [Resumen en español](README.es.md).

> **About the data.** C-MAPSS is *simulated* turbofan engine degradation data produced with NASA's Commercial Modular Aero-Propulsion System Simulation (Saxena et al., 2008). It is not spacecraft telemetry and not operational flight data. The archive is **not** redistributed here: the software downloads it from NASA's official open-data portal and verifies its SHA-256.

## Why this project

Most work on C-MAPSS jumps straight to remaining-useful-life models. This project looks at the step before: **what does it take for the data feeding those models to be validated, traceable and bit-for-bit reproducible, and what does that cost?** The pipeline was built to answer measurable questions:

| # | Question | Experiment |
|---|---|---|
| RQ1 | What does the official archive actually contain, compared to its documentation? | E1 |
| RQ2 | Which realistic data faults do declarative row-level contracts catch that ad-hoc checks miss? | E2 |
| RQ3 | How do pandas, Polars and DuckDB compare on the *same* verified transformation as data grows? | E3 |
| RQ4 | What do CSV, Parquet, DuckDB and PostgreSQL cost in size, write and query time? | E4 |
| RQ5 | Are runs reproducible at the byte level and at the logical level? | E5 |
| RQ6 | What does lineage capture cost? | E6 |
| RQ7 | Can HDF5 telemetry-like files be converted out of core with bounded memory? | E7 (and E8, blocked) |

## Architecture

```mermaid
flowchart LR
    Z[(CMAPSSData.zip<br/>pinned URL + SHA-256)] --> D[download<br/>verify + atomic rename]
    D --> P[parser<br/>source_line kept] --> B[bronze]
    B --> V{data contract<br/>YAML rules}
    V -- error rows --> Q[(quarantine)]
    V -- passed --> S[silver<br/>+ operating condition] --> G[gold<br/>train-fitted z-scores,<br/>rolling stats, RUL]
    B & Q & S & G -. SHA-256 + logical fingerprint .-> M[[manifest.json]]
    M --> API[FastAPI read-only] --> UI[Streamlit]
    G --> X[experiments E1-E8]
```

Details: [docs/architecture.md](docs/architecture.md) · [data contract](docs/data_contract.md) · [data governance](docs/data_governance.md) · [ADRs](docs/adr/README.md).

Key design decisions:

- **Contracts as data, evaluated as Polars expressions.** Rules (`not_null`, `unique`, `sequence`, `range`, `flatline`) live in YAML; each row gets the list of rules it failed. Error rows go to quarantine, warnings are reported. Range bounds are profiled from the **train split only** ([ADR 0002](docs/adr/0002-custom-row-level-contracts.md)).
- **Two kinds of hash per artifact.** A byte SHA-256 (exact file identity) and a *logical fingerprint* (content identity independent of file format and compression). They answer different questions; E5 measures both.
- **No leakage.** Normalisation statistics are fitted on the train split and applied to test.
- **Same transformation, three engines.** The gold layer is implemented in Polars (reference), pandas and DuckDB SQL; a test asserts equivalence (relative tolerance 1e-9) before any timing is trusted.
- **Isolated measurement.** Each benchmark repetition runs in a fresh subprocess; peak RSS is sampled every 5 ms; results are medians with IQR.

## Results

All numbers below come from executed runs stored under [experiments/results/](experiments/results/) (each with `experiment.json` recording config, environment, git commit and timings). Hardware: Intel64 Family 6 Model 183, 16 physical / 24 logical cores, 15.7 GB RAM, Windows 11, Python 3.12. Full analysis: [scientific_publication/05_experimental_results](scientific_publication/05_experimental_results/).

<!-- RESULTS:START -->
### E1 - archive audit

| measure | value |
|---|---|
| rows parsed | 265,256 |
| parse issues | 0 |
| lines with trailing whitespace | 265,256 |
| null values / duplicate keys | 0 / 0 |
| rows quarantined | 0 |
| RUL rows | 707 |
| operating conditions (all subsets) | 6 |
| unit counts differing from the readme | FD004 train: documented 248, observed 249; FD004 test: documented 249, observed 248 |
| informative sensors kept in gold | s2, s3, s4, s7, s9, s11, s12, s14, s15, s17, s20, s21 |

*Source: `experiments/results/E1/20261212T164823Z`*

### E2 - fault detection (pooled recall / precision)

Rates [0.001, 0.01, 0.05], seeds [0, 1, 2, 3, 4]. `contract_quarantine` = error rules only; `contract_all` = error + warning rules.

| fault | adhoc_baseline | contract_quarantine | contract_all |
|---|---|---|---|
| cycle_swap | 0.0000 / n/a | 1.0000 / 1.0000 | 1.0000 / 1.0000 |
| duplicate_row | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 0.9999 |
| null_value | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 |
| offset_drift | 0.0000 / n/a | 0.0078 / 1.0000 | 0.0078 / 1.0000 |
| out_of_range | 0.0000 / n/a | 1.0000 / 1.0000 | 1.0000 / 1.0000 |
| stuck_sensor | 0.0000 / n/a | 0.0000 / n/a | 1.0000 / 0.8993 |
| unit_change | 0.0000 / n/a | 1.0000 / 1.0000 | 1.0000 / 1.0000 |

*Source: `experiments/results/E2/20261212T164834Z`*

### E3 - processing engines (median wall time / median peak RSS increment)

| scale | duckdb | pandas | polars |
|---|---|---|---|
| x1 | 0.580 s / 485 MB | 0.902 s / 342 MB | 0.106 s / 454 MB |
| x2 | 1.021 s / 752 MB | 1.855 s / 785 MB | 0.172 s / 880 MB |
| x4 | 1.549 s / 1191 MB | 3.726 s / 1502 MB | 0.323 s / 1590 MB |
| x8 | 3.212 s / 1963 MB | 7.691 s / 2697 MB | 0.677 s / 2796 MB |
| x16 | 6.158 s / 3527 MB | 15.441 s / 4783 MB | 1.609 s / 5191 MB |

*Source: `experiments/results/E3/20261212T165654Z`*

### E4 - storage formats (medians; size in MiB, times in s)

| scale | format | size MiB | write s | q1_aggregate s | q2_unit_lookup s | q3_filter_single_column s |
|---|---|---|---|---|---|---|
| x1 | csv | 51.1 | 0.094 | 0.2006 | 0.1965 | 0.1958 |
| x1 | duckdb | 16.5 | 0.652 | 0.0463 | 0.0405 | 0.0407 |
| x1 | parquet_snappy | 18.0 | 0.078 | 0.0495 | 0.0416 | 0.0427 |
| x1 | parquet_zstd | 10.1 | 0.055 | 0.0509 | 0.0436 | 0.0414 |
| x1 | postgres | 69.3 | 2.185 | 0.1938 | 0.1823 | 0.1762 |
| x4 | csv | 393.0 | 0.287 | 0.2917 | 0.2870 | 0.2923 |
| x4 | duckdb | 221.8 | 0.950 | 0.0542 | 0.0403 | 0.0430 |
| x4 | parquet_snappy | 152.8 | 0.170 | 0.0542 | 0.0418 | 0.0427 |
| x4 | parquet_zstd | 127.4 | 0.182 | 0.0565 | 0.0425 | 0.0444 |
| x4 | postgres | 276.8 | 8.693 | 0.2930 | 0.2356 | 0.2372 |
| x16 | csv | 1761.8 | 1.594 | 0.7051 | 0.6852 | 0.7083 |
| x16 | duckdb | 1090.5 | 2.623 | 0.0960 | 0.0412 | 0.0574 |
| x16 | parquet_snappy | 691.9 | 0.770 | 0.0904 | 0.0450 | 0.0541 |
| x16 | parquet_zstd | 596.3 | 0.817 | 0.0904 | 0.0451 | 0.0592 |
| x16 | postgres | 1105.3 | 35.184 | 0.7094 | 0.4764 | 0.4962 |

*Source: `experiments/results/E4/20261212T170314Z`*

### E5 - reproducibility (3 independent runs, platform `win32`)

7/7 artifacts byte-identical, 7/7 logically identical.

| artifact | rows | identical bytes | identical content |
|---|---|---|---|
| bronze | 265,256 | yes | yes |
| rul | 707 | yes | yes |
| quarantine | 0 | yes | yes |
| silver | 265,256 | yes | yes |
| conditions | 6 | yes | yes |
| gold | 265,256 | yes | yes |
| normalization | 14 | yes | yes |

*Source: `experiments/results/E5/20261212T171636Z`*

### E6 - lineage overhead (full pipeline on the real archive)

| lineage | median s | IQR s | n |
|---|---|---|---|
| false | 5.489 | 0.057 | 7 |
| true | 8.587 | 0.026 | 7 |

Overhead: 3.098 s (56.4 %) of the median full-pipeline time.

*Source: `experiments/results/E6/20261212T171710Z`*

### E7 - out-of-core HDF5 to Parquet (5,000,000 rows, 1810 MiB input; SYNTHETIC random numbers in the N-CMAPSS layout - not engine data)

| chunk_rows | median wall s | median peak RSS increment MB |
|---|---|---|
| 50,000 | 22.36 | 130 |
| 250,000 | 17.97 | 352 |
| 1,000,000 | 9.29 | 1148 |
| 5,000,000 | 9.58 | 3646 |

*Source: `experiments/results/E7/20261212T171235Z`*

### E8 - N-CMAPSS ingestion

**NOT YET EXECUTED** - UNAVAILABLE - official download returned HTTP 403 on 2026-12-11

*Source: `experiments/results/E8/20261212T171549Z`*
<!-- RESULTS:END -->

## Quick start

Requirements: Python 3.12+, ~200 MB disk for the data and runs. Docker is optional.

```bash
git clone https://github.com/fabnupi23/vector-space-data-engineering.git
cd vector-space-data-engineering
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev,api,dashboard,figures]"

vsde demo                 # synthetic archive, no download (labelled SYNTHETIC)
vsde download cmapss      # official NASA archive, size + SHA-256 verified
vsde run                  # writes runs/<run_id>/ with manifest.json
vsde experiment E1        # writes experiments/results/E1/<timestamp>/
vsde serve                # API on http://127.0.0.1:8000/docs
streamlit run src/vsde/dashboard/app.py
```

With Docker:

```bash
docker compose run --rm pipeline          # demo run (VSDE_JOB=demo by default)
VSDE_JOB=run docker compose run --rm pipeline
docker compose up api dashboard           # API :8000, dashboard :8501
```

Configuration is via environment variables (`VSDE_` prefix); see [.env.example](.env.example). The PostgreSQL storage benchmark (E4) only runs when `VSDE_POSTGRES_DSN` is set; use a throwaway database.

## Reproducing the results

```bash
vsde download cmapss
for e in E1 E2 E3 E4 E5 E6 E7 E8; do vsde experiment $e; done
python scripts/compare_fingerprints.py runs/<run_a> runs/<run_b> --require-identical
```

CI runs the pipeline twice on the real archive and checks the manifests are identical, and reports agreement with the fingerprints recorded in E5. Step-by-step: [reproducibility guide](scientific_publication/04_technical_documentation/reproducibility_guide.md).

## API

Read-only, serves `runs/` and `experiments/results/`. Interactive docs at `/docs`.

| Method | Path | Returns |
|---|---|---|
| GET | `/health` | status and version |
| GET | `/runs` | run summaries (id, status, row counts) |
| GET | `/runs/{run_id}` | full manifest |
| GET | `/runs/{run_id}/quality` | contract report |
| GET | `/runs/{run_id}/lineage` | lineage graph (nodes, edges) |
| GET | `/experiments` | experiments and their latest result |
| GET | `/experiments/{eid}` | `experiment.json` + metrics |
| GET | `/experiments/{eid}/tables/{table}` | a result table as JSON records |

Path parameters are validated against strict patterns and resolved paths are checked to stay inside the data roots.

## Project layout

```
configs/                 sources, pipeline, contracts, experiments (YAML)
src/vsde/
  sources/               pinned sources, verified download, parsers
  quality/               contract model, validation, profiling
  pipeline/              bronze/silver/gold, run orchestration
  lineage/               manifests, fingerprints, lineage graph
  faults/                fault injection + detection scoring
  bench/                 engines, storage formats, isolated worker
  experiments/           E1-E8
  api/ dashboard/        FastAPI, Streamlit
tests/                   pytest (unit, property-based, real-data)
experiments/results/     executed results (versioned)
scientific_publication/  proposal, methodology, results, paper, metadata
docs/                    architecture, contract, governance, ADRs
```

## Quality

`ruff` (lint + format), `mypy --strict`, `pytest` with coverage, `pip-audit`, all enforced in CI. Tests marked `real_data` run when the archive is present; tests marked `postgres` need `VSDE_POSTGRES_DSN`.

## Limitations

- C-MAPSS is simulated; findings about the pipeline are not claims about real engine or spacecraft telemetry.
- Benchmarks were run on one Windows workstation; absolute times will differ elsewhere, and only relative behaviour is discussed.
- The fault injection model is synthetic; detection rates describe these fault definitions, not field data.
- N-CMAPSS could not be downloaded from its official source (HTTP 403 at the time of writing); E7 uses a synthetic HDF5 file and E8 is **NOT YET EXECUTED**.
- The literature comparison is preliminary; no novelty claim is made.

## Citation

See [CITATION.cff](CITATION.cff). A DOI will only be listed once a release has been archived.

## License

Code: [MIT](LICENSE). The C-MAPSS data is not part of this repository and is not covered by this licence.
