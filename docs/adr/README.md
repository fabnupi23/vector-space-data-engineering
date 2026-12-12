# Architecture Decision Records

| ADR | Decision | Status |
|---|---|---|
| [0001](0001-polars-reference-engine.md) | Polars as the pipeline's reference engine; pandas and DuckDB as benchmark peers | accepted |
| [0002](0002-custom-row-level-contracts.md) | Own declarative contracts evaluated as Polars expressions instead of a validation framework | accepted |
| [0003](0003-two-identities-per-artifact.md) | Byte hash and logical fingerprint for every artifact | accepted |
| [0004](0004-file-based-manifests.md) | File-based JSON manifests instead of a metadata server | accepted |
| [0005](0005-train-only-fitting.md) | Fit bounds and normalisation on the training split only | accepted |
| [0006](0006-subprocess-benchmarks.md) | One fresh process per benchmark repetition | accepted |
| [0007](0007-dataset-selection.md) | C-MAPSS now, N-CMAPSS when obtainable, no unofficial mirrors | accepted |
