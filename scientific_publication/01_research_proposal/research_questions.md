# Research questions

**Main question.** How can a reproducible data engineering architecture improve the ingestion, validation, transformation, traceability, storage and processing of aerospace-related telemetry-like time-series datasets?

| ID | Question | Experiment |
|---|---|---|
| RQ1 | What data quality defects and documentation inconsistencies does the official C-MAPSS archive contain? | E1 |
| RQ2 | How much more of a set of controlled, realistic data defects does a row-level contract detect than ad hoc notebook cleaning, and at what false-positive cost? | E2 |
| RQ3 | How do pandas, Polars and DuckDB compare in time and memory for the same time-series feature transformation as data size grows on a 16 GB workstation? | E3 |
| RQ4 | How do CSV, Parquet (snappy, zstd), DuckDB native storage and PostgreSQL compare in size, write time and analytical query time for this data? | E4 |
| RQ5 | Are pipeline outputs bitwise and logically identical across repeated runs, and across operating systems? | E5 |
| RQ6 | What does lineage tracking (hashing, fingerprinting, manifests) cost in run time? | E6 |
| RQ7 | Does chunked HDF5 conversion bound peak memory independently of file size? | E7 (synthetic), E8 (real N-CMAPSS, blocked) |
