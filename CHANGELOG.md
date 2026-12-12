# Changelog

All notable changes are documented here. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versioning: [SemVer](https://semver.org/).

## [0.1.0] - 2026-12-12

### Added
- Verified download of the official NASA C-MAPSS archive (pinned size and SHA-256); N-CMAPSS chunked HDF5-to-Parquet converter (source currently unavailable, see `configs/sources.yaml`).
- Bronze / contract validation / quarantine / silver / gold pipeline with run manifests (byte SHA-256 + logical fingerprints, config hash, git commit, environment).
- YAML data contracts (not_null, unique, sequence, range, flatline) evaluated as Polars expressions; bounds profiled from the train split.
- Fault injection with ground truth (7 fault types) and detector evaluation.
- Equivalent gold transformation on pandas, Polars and DuckDB; storage benchmark (CSV, Parquet snappy/zstd, DuckDB, PostgreSQL).
- Experiments E1-E7 with recorded results; E8 (lineage completeness under failure scenarios) reported as NOT YET EXECUTED.
- Read-only FastAPI service, Streamlit dashboard, Docker image and Compose stack, CI (quality, reproducibility, Docker).
- Scientific publication package (`scientific_publication/`).
