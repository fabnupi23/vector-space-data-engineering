# Architecture decisions

Full records: [`docs/adr/`](../../docs/adr/README.md).

| ADR | Decision | Main trade-off |
|---|---|---|
| 0001 | Polars as reference engine; pandas/DuckDB re-implementations only for benchmarking, verified equivalent | one production engine vs. a fair, specification-level comparison |
| 0002 | Own declarative row-level contracts (Polars expressions) | full row masks and time-series rules vs. ecosystem features of established tools |
| 0003 | Byte hash + logical fingerprint per artifact | distinguishes encoding changes from data changes; costs one extra pass per table |
| 0004 | File-based JSON manifests | no server, portable runs vs. no cross-run query engine |
| 0005 | Fit bounds and normalisation on train only | no leakage vs. test rows outside the train envelope get flagged |
| 0006 | One process per benchmark repetition | clean, attributable measurements vs. interpreter start-up cost outside the timed section |
| 0007 | Official C-MAPSS only; N-CMAPSS when obtainable | provenance integrity vs. a missing large-scale real dataset |
