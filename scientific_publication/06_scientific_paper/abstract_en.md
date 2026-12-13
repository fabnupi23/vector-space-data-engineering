# Abstract (English)

> Copied from Section *Abstract* of `scientific_paper_en.md`; edit the paper first and copy again so the two stay identical.

**A Reproducible Data Engineering Pipeline for Aerospace-Related Time Series: Data Quality, Traceability and Processing Trade-offs on NASA C-MAPSS**

Fabián Núñez Pinzón — VECTOR SPACE AI LAB (independent research initiative)

Studies that use the NASA C-MAPSS turbofan degradation benchmark usually report model accuracy. They rarely report how the data was prepared, which makes results hard to compare across studies. This report presents an open, tested data engineering pipeline for C-MAPSS and evaluates it empirically.

**What the pipeline does:**

- Downloads the official archive and verifies its SHA-256.
- Validates every row against a declarative contract and quarantines the rows that fail.
- Records, for each artifact, both a byte hash and a format-independent logical fingerprint in a run manifest.
- Derives features with normalisation statistics fitted on the training split only.

**What the eight experiments evaluate:**

- An audit of the archive.
- Detection of seven injected fault types with known ground truth.
- Three processing engines (pandas, Polars, DuckDB) on the same verified transformation, up to 4.2 million rows.
- Five storage options.
- Run-to-run reproducibility.
- The cost of lineage capture.
- Out-of-core HDF5 conversion.

**Main findings:**

- The archive is clean at row level, but its readme swaps the unit counts of subset FD004.
- A row-level contract, including rules that check order within a trajectory, detects four fault types that typical ad hoc cleaning misses entirely. A deliberately subtle drift fault goes undetected, as the design intended.
- The first reproducibility check found that a Parquet output was not byte-identical across runs even though its values were. Fixing the writer made all seven artifacts byte-identical.

Engine, storage and lineage costs are reported as measured on one machine. They support relative statements only. C-MAPSS is simulated data, and none of the findings is a claim about operational flight or spacecraft telemetry.

**Keywords:** data engineering; data quality; data contracts; data lineage; reproducibility; time series; prognostics; C-MAPSS; Parquet; Polars; DuckDB.
