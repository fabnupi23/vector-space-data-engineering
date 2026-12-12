# Research objectives

**General objective.** Design, implement and evaluate a reproducible, lineage-tracked data engineering pipeline for the NASA C-MAPSS turbofan degradation archive.

**Specific objectives.**

1. Acquire the dataset through its official channel with integrity verification (pinned size and SHA-256).
2. Formalise data expectations as a versioned contract with row-level outcomes and a quarantine.
3. Implement deterministic silver and gold transformations (operating conditions, train-fitted normalisation, rolling statistics, RUL labels) with leakage-free fitting.
4. Record provenance for every artifact (byte hash, logical fingerprint, configuration, code version, environment).
5. Quantify detection quality, engine and storage performance, reproducibility and lineage overhead with real executions (E1-E7).
6. Publish code, protocols, results and limitations so that every number can be regenerated.
