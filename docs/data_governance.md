# Data governance

## What this repository contains and what it does not

| Material | In repository | Why |
|---|---|---|
| Source code, configs, contracts, tests | yes | MIT licence |
| Profiled bounds (`cmapss_bounds.yaml`) | yes | derived statistics (min/max per column) |
| Experiment result tables, metrics, figures | yes | aggregate measurements produced by this code |
| C-MAPSS archive (`CMAPSSData.zip`) | **no** | licence not specified by the publisher; downloaded by `vsde download` and verified by SHA-256 |
| Pipeline outputs (`runs/`) | **no** | regenerable; contain the full dataset |
| N-CMAPSS | **no** | not obtained (official download returned HTTP 403 on 2026-12-11) |
| Synthetic archives | generated at test time | random numbers in C-MAPSS format, labelled SYNTHETIC |

## Source record

| Field | C-MAPSS |
|---|---|
| Title | CMAPSS Jet Engine Simulated Data |
| Publisher | NASA Prognostics Center of Excellence (PCoE), NASA Ames Research Center |
| Landing page | https://data.nasa.gov/dataset/cmapss-jet-engine-simulated-data |
| Download | https://data.nasa.gov/docs/legacy/CMAPSSData.zip |
| Size / SHA-256 | 12,425,978 bytes / `74bef434a34db25c7bf72e668ea4cd52afe5f2cf8e44367c55a82bfd91a5a34f` |
| Licence | "License not specified" (data.nasa.gov); access level public |
| Nature | Simulated with the C-MAPSS model. **Not** operational engine or spacecraft telemetry |
| Citation | Saxena, Goebel, Simon, Eklund (2008), PHM08 |
| Verified | 2026-12-11 |

A second catalogue entry for the original C-MAPSS
(https://data.nasa.gov/dataset/c-mapss-aircraft-engine-simulator-data) was marked
unavailable on the same date; the entry above is the one used.

## Rules

1. Never commit raw or processed copies of the dataset.
2. Every run records the archive hash; a mismatching archive is rejected.
3. Results tables contain aggregates, keys and counts, not the sensor time series.
4. Synthetic data is only used for tests, CI and demos, and is always labelled as such.
5. The project is independent. It is not affiliated with, endorsed or sponsored by NASA.
