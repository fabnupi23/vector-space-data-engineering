# Architecture

## Context

`vector-space-data-engineering` (package `vsde`) turns the NASA C-MAPSS archive (simulated
turbofan run-to-failure trajectories) into analysis-ready, auditable tables. The goal is not
the tables themselves but the *properties* of the process: every row is validated against an
explicit contract, every artifact is traceable to its inputs, configuration and code, and a
re-run produces identical bytes.

## Component view

```mermaid
flowchart LR
    subgraph Sources
        S1[(CMAPSSData.zip<br/>pinned URL + SHA-256)]
        S2[(N-CMAPSS HDF5<br/>blocked: HTTP 403)]
    end
    subgraph vsde.sources
        D[download<br/>verify size + hash<br/>atomic rename]
        P[cmapss parser<br/>whitespace-robust<br/>source_line kept]
        H[ncmapss converter<br/>chunked HDF5 to Parquet]
    end
    subgraph vsde.pipeline
        B[bronze<br/>typed, source order]
        V{contract<br/>vsde.quality}
        Q[(quarantine)]
        SV[silver<br/>validated + condition id]
        G[gold<br/>z-scores, rolling stats, RUL]
    end
    M[[manifest.json<br/>vsde.lineage]]
    API[FastAPI<br/>read-only]
    UI[Streamlit]
    X[experiments E1-E8<br/>vsde.experiments + vsde.bench]

    S1 --> D --> P --> B --> V
    V -- error rows --> Q
    V -- passed --> SV --> G
    S2 -.-> H -.-> B
    B & Q & SV & G -. hashes, fingerprints, params .-> M
    M --> API --> UI
    G --> X
    B --> X
```

## Medallion layers

| Layer | Content | Order | Written by |
|---|---|---|---|
| bronze | every parsed row, typed (`BRONZE_SCHEMA`), plus `source_file` and `source_line` | file order | `ingest` |
| quarantine | rows failing an *error* rule, with `failed_rules` | file order | `validate` |
| silver | passed rows + discrete operating `condition` | (subset, split, unit, cycle) | `silver` |
| gold | normalised informative sensors, trailing rolling mean/std, `rul`, `rul_capped` | (subset, split, unit, cycle) | `gold` |

Bronze keeps the file order on purpose: the sequence rule (`cycle == 1, 2, 3, ...` per
trajectory) is only meaningful in the order the rows were recorded.

## Module map

| Module | Responsibility |
|---|---|
| `vsde.sources.registry` | Pinned source specifications (`configs/sources.yaml`) |
| `vsde.sources.download` | Streaming download, size + SHA-256 verification, atomic rename |
| `vsde.sources.cmapss` | C-MAPSS text parser; parse issues are reported, never silently dropped |
| `vsde.sources.ncmapss` | Out-of-core HDF5 to Parquet conversion with bounded memory |
| `vsde.quality.contract` | Declarative contract model (YAML) |
| `vsde.quality.validate` | Row-level rule evaluation (Polars expressions) and table rules |
| `vsde.quality.profile` | Descriptive profile and train-split range bounds |
| `vsde.pipeline.transform` | Silver and gold transformations (reference implementation) |
| `vsde.pipeline.run` | Orchestration and run layout |
| `vsde.lineage.manifest` | Manifest model, code/environment capture, lineage graph |
| `vsde.faults` | Fault injection with ground truth and detection scoring |
| `vsde.bench` | Engine and storage implementations, isolated measurement worker |
| `vsde.experiments` | Experiment protocols E1-E8 and result directories |
| `vsde.api` / `vsde.dashboard` | Read-only HTTP API and Streamlit UI |

Dependencies point inwards: `pipeline` depends on `sources`, `quality` and `lineage`;
`bench`, `faults` and `experiments` depend on `pipeline`; nothing in the core depends on the
API, the dashboard or the experiments.

## Run layout and provenance

```
runs/<UTC timestamp>-<config hash prefix>/
  manifest.json          stages, inputs/outputs (sha256 + fingerprint + rows), params,
                         config + config hash, git commit + dirty flag, library versions
  quality_report.json    per-rule outcomes with sample keys
  bronze/ quarantine/ silver/ gold/   Parquet (zstd level 3)
```

Two identities are recorded for every artifact (see `vsde.hashing`):

* **sha256** - bytes on disk; sensitive to encoder version and settings.
* **fingerprint** - logical content hash (column names, logical types, IEEE-754/UTF-8
  values in row order); independent of the storage format.

Keeping both separates "the data changed" from "only the encoding changed", which matters
when a library upgrade alters Parquet bytes but not a single value.

## Deployment

Local first (16 GB laptop). `compose.yaml` runs a one-shot pipeline job, the API and the
dashboard; Docker is validated in CI. No cloud resources are required or used.
