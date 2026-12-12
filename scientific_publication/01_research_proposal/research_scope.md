# Scope

**In scope.** The four C-MAPSS subsets (FD001-FD004, train and test, RUL files); batch processing on a single workstation (Windows 11, 16 GB RAM) and on GitHub-hosted Linux runners; engines pandas 3, Polars 2, DuckDB 2; storage CSV, Parquet, DuckDB, PostgreSQL 17.

**Out of scope.** Remaining-useful-life prediction models and their accuracy (the gold table is prepared for them but no model is trained or evaluated here); streaming ingestion; distributed processing; operational telemetry of any vehicle.

**Constraints.** No paid infrastructure. Raw data is not redistributed. N-CMAPSS experiments depend on the official download becoming available.

**Generalisation limits.** Findings concern one dataset family and one hardware profile; performance numbers are machine-specific and are reported with their environment.
