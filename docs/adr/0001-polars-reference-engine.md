# ADR 0001 - Polars as reference engine

**Context.** The pipeline needs vectorised group-wise window operations (rolling statistics per trajectory) on a 16 GB laptop, and the research question compares engines.

**Decision.** Implement the pipeline in Polars (lazy API for the gold stage). Re-implement the gold transformation in pandas and DuckDB SQL with identical semantics, verified equal to the Polars output (relative tolerance 1e-9) by a test, and use the three versions only for experiment E3.

**Alternatives.** pandas only (the de-facto default, but single-threaded and memory-hungry for wide window operations); DuckDB only (excellent, but SQL-only transformations are harder to unit-test piecewise).

**Consequences.** One engine in production code; the benchmark compares implementations of a single specification instead of three different jobs. Polars' API changes between major versions are a maintenance risk, mitigated by a pinned major version (`polars>=2.2,<3`).
