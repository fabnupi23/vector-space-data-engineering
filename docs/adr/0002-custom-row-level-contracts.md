# ADR 0002 - Own row-level contracts instead of a validation framework

**Context.** Experiment E2 measures detection precision/recall, which needs the exact set of rows each rule flags. Several rules are time-series specific (per-trajectory sequence, flatline runs).

**Decision.** A small declarative contract (YAML, validated by Pydantic) whose rules compile to Polars boolean expressions, one `__fail__<rule>` column per rule.

**Alternatives.** Pandera, Great Expectations, Deequ (Schelter et al., 2018). They are mature and feature-rich and can report failing records, but per-trajectory sequence and flatline checks would be custom checks in any of them, the row mask would have to be reconstructed from their failure reports, and they would add a large dependency for five rule types. Deequ also requires Spark.

**Consequences.** Full control and row-level masks; about 250 lines to maintain. The contract format is not interoperable with those tools; a converter is future work.
