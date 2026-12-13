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

**Key findings**

- **Archive (E1).** The official archive is clean at row level: 0 parse issues, nulls, duplicate keys or quarantined rows. Its readme swaps the FD004 unit counts.
- **Fault detection (E2).** The contract detects 6 of 7 injected fault types, against 2 for typical ad-hoc cleaning. Order-aware rules catch swapped cycles and frozen sensors, which are invisible row by row. The subtle drift fault, used as a control, stays undetected as designed.
- **Engines (E3).** At 4.2 M rows, Polars runs the same verified transformation in 1.28 s, DuckDB in 5.85 s and pandas in 13.18 s. DuckDB uses the least memory (3.6 GB against 5.4 GB for Polars).
- **Storage (E4).** Parquet zstd is the smallest format (2.95x smaller than CSV) and is among the fastest to write and query. Loading PostgreSQL takes 41x longer.
- **Reproducibility (E5).** All 7 artifacts are byte-identical and logically identical across runs. This holds only after pinning the Parquet row-group layout; before that, the values matched but the bytes did not.
- **Lineage (E6).** Lineage capture costs 0.78 s (40%) on a 1.94 s pipeline.
- **Out-of-core (E7).** Chunked HDF5 conversion bounds memory by chunk size, from 131 MB to 3.6 GB. It was tested on a synthetic file; E8 on real N-CMAPSS is **NOT YET EXECUTED**.

**Where the numbers come from.** Every number below comes from an executed run stored under [experiments/results/](experiments/results/). Each run has an `experiment.json` that records the configuration, environment, git commit, power state and machine load. All reported runs use commit `8e0daa9` with a clean tree, and the timing experiments ran on AC power. Runs that were discarded, and why, are listed in [experiments/results/README.md](experiments/results/README.md).

**Hardware.** Intel Core i7-13700HX (8 performance + 8 efficiency cores, 24 threads), 15.7 GB RAM, Windows 11, Python 3.12. Absolute times are specific to this machine.

**More detail.** Full analysis: [scientific_publication/05_experimental_results](scientific_publication/05_experimental_results/). Paper: [EN](scientific_publication/06_scientific_paper/scientific_paper_en.md) · [ES](scientific_publication/06_scientific_paper/scientific_paper_es.md) · [PDF](scientific_publication/07_publication_formats/paper.pdf).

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

*Source: `experiments/results/E1/20261212T234109Z` (on AC power; min. available RAM 5.0 GB; busiest other process: claude.exe at 60% of one core)*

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

*Source: `experiments/results/E2/20261212T234130Z` (on AC power; min. available RAM 4.8 GB; busiest other process: System at 22% of one core)*

### E3 - processing engines (median wall time / median peak RSS increment)

| scale | duckdb | pandas | polars |
|---|---|---|---|
| x1 | 0.565 s / 481 MB | 0.769 s / 340 MB | 0.090 s / 476 MB |
| x2 | 0.984 s / 741 MB | 1.565 s / 783 MB | 0.173 s / 907 MB |
| x4 | 1.518 s / 1205 MB | 3.120 s / 1482 MB | 0.314 s / 1612 MB |
| x8 | 3.063 s / 1982 MB | 6.549 s / 2892 MB | 0.618 s / 2803 MB |
| x16 | 5.855 s / 3576 MB | 13.179 s / 4825 MB | 1.280 s / 5432 MB |

*Source: `experiments/results/E3/20261213T020227Z` (on AC power; min. available RAM 6.0 GB; busiest other process: mscorsvw.exe at 94% of one core)*

### E4 - storage formats (medians; size in MiB, times in s)

| scale | format | size MiB | write s | Q1 s | Q2 s | Q3 s |
|---|---|---|---|---|---|---|
| x1 | csv | 51.1 | 0.087 | 0.1829 | 0.1789 | 0.1756 |
| x1 | duckdb | 16.5 | 0.490 | 0.0390 | 0.0347 | 0.0347 |
| x1 | parquet_snappy | 18.0 | 0.051 | 0.0416 | 0.0366 | 0.0360 |
| x1 | parquet_zstd | 10.1 | 0.055 | 0.0432 | 0.0367 | 0.0367 |
| x1 | postgres | 69.3 | 1.572 | 0.1564 | 0.1451 | 0.1455 |
| x4 | csv | 393.0 | 0.255 | 0.2681 | 0.2588 | 0.2532 |
| x4 | duckdb | 221.8 | 0.857 | 0.0474 | 0.0347 | 0.0380 |
| x4 | parquet_snappy | 152.8 | 0.163 | 0.0496 | 0.0367 | 0.0383 |
| x4 | parquet_zstd | 127.4 | 0.171 | 0.0511 | 0.0374 | 0.0399 |
| x4 | postgres | 276.8 | 7.075 | 0.2475 | 0.2136 | 0.2308 |
| x16 | csv | 1761.8 | 1.387 | 0.7488 | 0.7480 | 0.6645 |
| x16 | duckdb | 1090.5 | 2.478 | 0.0862 | 0.0360 | 0.0504 |
| x16 | parquet_snappy | 691.9 | 0.757 | 0.0836 | 0.0386 | 0.0485 |
| x16 | parquet_zstd | 596.3 | 0.741 | 0.0861 | 0.0385 | 0.0515 |
| x16 | postgres | 1105.3 | 30.480 | 0.6284 | 0.4056 | 0.4321 |

Q1 = `q1_aggregate`; Q2 = `q2_unit_lookup`; Q3 = `q3_filter_single_column`.

*Source: `experiments/results/E4/20261213T014952Z` (on AC power; min. available RAM 6.2 GB; busiest other process: mscorsvw.exe at 92% of one core)*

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

*Source: `experiments/results/E5/20261213T001139Z` (on battery; this experiment does not measure time; min. available RAM 6.4 GB; busiest other process: svchost.exe at 36% of one core)*

### E6 - lineage overhead (full pipeline on the real archive)

| lineage | median s | IQR s | n |
|---|---|---|---|
| false | 1.935 | 0.017 | 7 |
| true | 2.715 | 0.035 | 7 |

Overhead: 0.780 s (40.3 %) of the median full-pipeline time.

*Source: `experiments/results/E6/20261213T015656Z` (on AC power; min. available RAM 6.3 GB; busiest other process: mscorsvw.exe at 99% of one core)*

### E7 - out-of-core HDF5 to Parquet (5,000,000 rows, 1810 MiB input; SYNTHETIC random numbers in the N-CMAPSS layout - not engine data)

| chunk_rows | median wall s | median peak RSS increment MB |
|---|---|---|
| 50,000 | 19.26 | 131 |
| 250,000 | 16.07 | 353 |
| 1,000,000 | 8.36 | 1151 |
| 5,000,000 | 8.52 | 3646 |

*Source: `experiments/results/E7/20261213T015748Z` (on AC power; min. available RAM 6.3 GB; busiest other process: mscorsvw.exe at 92% of one core)*

### E8 - N-CMAPSS ingestion

**NOT YET EXECUTED** - UNAVAILABLE - official download returned HTTP 403 on 2026-12-11

*Source: `experiments/results/E8/20261213T001956Z` (on battery; this experiment does not measure time; min. available RAM 6.5 GB; busiest other process: chrome.exe at 22% of one core)*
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
