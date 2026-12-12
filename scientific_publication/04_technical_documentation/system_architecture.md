# System architecture

The canonical, maintained description is [`docs/architecture.md`](../../docs/architecture.md) (component diagram, medallion layers, module map, run layout). This page summarises what the paper relies on.

* **Layers.** bronze (typed, file order, `source_line`) -> contract evaluation -> quarantine | silver (validated, condition id, sorted) -> gold (train-fitted normalisation, rolling statistics, RUL labels).
* **Provenance.** One `manifest.json` per run: per stage inputs/outputs with SHA-256, logical fingerprint, row count and size; parameters; configuration and its hash; git commit and dirty flag; Python and library versions; source URL, licence and archive hash.
* **Interfaces.** CLI (`vsde`), read-only FastAPI (`/runs`, `/runs/{id}`, `/runs/{id}/quality`, `/runs/{id}/lineage`, `/experiments/...`), Streamlit dashboard that consumes the API.
* **Measurement harness.** `vsde.bench` (fresh process per repetition, RSS sampling) and `vsde.experiments` (result directories with environment capture).
