# Final implementation report: vector-space-data-engineering v0.1.0

**Date:** 2026-12-13. **Author:** Fabián Núñez Pinzón (VECTOR SPACE AI LAB, an independent research initiative).

**Repository:** https://github.com/fabnupi23/vector-space-data-engineering (MIT).

**Overall status: COMPLETED for v0.1.0.** Experiment E8 is PENDING EXPERIMENTS because its data is not accessible. The manuscript is a DRAFT pending owner review.

## 1. Scope delivered

| Component | Status | Where |
|---|---|---|
| Pinned, verified download of C-MAPSS (SHA-256, atomic rename) | COMPLETED | `src/vsde/sources/` |
| Parser keeping source file and line | COMPLETED | `sources/cmapss.py` |
| Declarative row-level contract: `not_null`, `unique`, `sequence`, `range`, `flatline`, plus table rules | COMPLETED | `quality/`, `configs/contracts/` |
| Medallion pipeline (bronze, quarantine, silver, gold) with train-only fitting | COMPLETED | `pipeline/` |
| Run manifests with byte SHA-256 and logical fingerprint per artifact | COMPLETED | `lineage/`, `hashing.py` |
| Deterministic Parquet writer (rechunk + fixed row-group size) | COMPLETED | `pipeline/run.py` |
| Fault injection with ground truth (7 fault types) | COMPLETED | `faults/` |
| Same gold transformation in Polars, pandas and DuckDB, with an equivalence test | COMPLETED | `bench/engines.py` |
| Storage benchmark: CSV, Parquet snappy/zstd, DuckDB, PostgreSQL | COMPLETED | `bench/storage.py` |
| Subprocess benchmark harness: RSS sampling, median/IQR, power state and machine load recorded | COMPLETED | `bench/`, `experiments/common.py` |
| Experiments E1–E8 as versioned configurations, run by `vsde experiment <EID>` | COMPLETED (E8 not executable) | `configs/experiments/`, `experiments/suite.py` |
| Read-only FastAPI service and Streamlit dashboard | COMPLETED | `api/`, `dashboard/` |
| CLI (`vsde`) | COMPLETED | `cli.py` |
| Docker image and Compose stack | COMPLETED; validated in CI, not locally (Docker is not installed on the development machine) | `Dockerfile`, `compose.yaml` |
| Architecture docs and 7 ADRs | COMPLETED | `docs/` |
| Scientific publication package (folders 01–10) | See [SCIENTIFIC_PUBLICATION_STATUS.md](SCIENTIFIC_PUBLICATION_STATUS.md) | `scientific_publication/` |

## 2. Quality gates (measured 2026-12-13)

| Gate | Result |
|---|---|
| `ruff check` and `ruff format --check` (src, tests, scripts) | pass |
| `mypy --strict` on `src` (38 files) | pass, no issues |
| pytest, development machine, real archive present | 110 passed, 0 failed; coverage 94% (statements and branches) |
| pytest, fresh clone and fresh venv, no data | 108 passed, 2 skipped (tests that need the real archive) |
| Secret scan of tracked files (key and token patterns, private keys, personal email) | no findings |
| Restricted data in git | none: `data/`, `runs/` and `experiments/work/` are git-ignored, and no C-MAPSS file is tracked |
| GitHub Actions CI (lint, types, tests, pip-audit, Docker smoke test, real-data reproducibility) | see the CI badge in the README and section 5 |

## 3. Experiments

All reported executions come from commit `8e0daa9` with a clean tree. The timing experiments ran on AC power. Discarded executions are kept, each with the reason it was discarded, in `experiments/results/README.md`.

| ID | Status | Headline |
|---|---|---|
| E1 | COMPLETED | The archive is clean at row level; the readme swaps the FD004 unit counts. |
| E2 | COMPLETED | The contract detects 6 of 7 fault types and the ad hoc baseline 2. `stuck_sensor` precision is 0.899, a limit set by the fault definition. |
| E3 | COMPLETED | At 4.2 M rows: Polars 1.28 s, DuckDB 5.85 s, pandas 13.18 s. DuckDB uses the least memory. |
| E4 | COMPLETED | Parquet zstd is the smallest format (596 MiB at x16, against 1,762 MiB for CSV). Loading PostgreSQL takes 41 times as long as writing Parquet. |
| E5 | COMPLETED | 7/7 artifacts byte-identical and logically identical. |
| E6 | COMPLETED | Lineage adds 0.78 s (40%) to a 1.94 s pipeline. |
| E7 | COMPLETED (synthetic file) | Peak memory follows chunk size: 131 MB to 3,646 MB. |
| E8 | **PENDING EXPERIMENTS** | N-CMAPSS official download returned HTTP 403 (2026-12-11). NOT YET EXECUTED. |

## 4. Problems found and fixed during the work

| Problem | How it was found | Fix |
|---|---|---|
| The gold Parquet file was not byte-identical across runs, although its values were | E5, preliminary run (6/7 identical) | Rechunk plus a fixed `row_group_size`, with a regression test that reproduces the old behaviour |
| Timings about 2.5 times slower on battery | Comparing preliminary runs | Power state recorded in every `experiment.json`; only AC runs are reported for timing |
| Timings disturbed by a background application | Unstable IQRs at scale 16 | Machine load (CPU, free memory, busiest processes) recorded with every execution |
| Redundant fingerprinting (11 instead of 8 per run) | E6 overhead analysis | Stage inputs reuse the identity already computed for outputs; a test asserts 8 computations |
| `git_dirty` set by result files | Experiment metadata | The dirty check excludes `experiments/results/` |
| Transient bimodal pandas timings on a hybrid CPU | Per-repetition inspection of E3 | E3 re-run after a placement probe; documented as a limitation |

## 5. Publication on GitHub

- 2026-12-13: public repository created and `main` pushed.
- Version tag `v0.1.0` and a GitHub release are created once CI on `main` is green. The status is recorded in the institutional progress log.
- Nothing has been deposited on Zenodo, and no DOI exists.

## 6. Known limitations and open items

- **One machine.** All results come from one Windows laptop with a hybrid CPU. They support relative statements only.
- **Simulated data.** C-MAPSS is simulated; no claim is made about real engines or spacecraft.
- **E8.** Blocked by data access. Re-run `vsde experiment E8` when the official source is reachable.
- **Validation library comparison.** No comparison with an established validation library yet (future work).
- **Docker.** Docker is validated only in CI.

See `scientific_publication/05_experimental_results/limitations.md` for the full list.
