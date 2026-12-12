# Related work - positioning

| Work | Focus | What this project shares | How this project differs |
|---|---|---|---|
| Schelter et al. 2018 (Deequ) | declarative data unit tests at scale | declarative constraints, quality metrics | time-series order rules; row-level masks; evaluated against injected faults with ground truth; single-node |
| Breck et al. 2019 (TFX data validation) | schema validation, skew detection in production ML | schema-first validation before training | offline research pipeline; no training/serving setting |
| Biessmann et al. 2021 | review of automated data validation in ML systems | motivation | concrete implementation and measurement |
| Ehrlinger & Wöß 2022 | survey of DQ tools | profiling + measurement + monitoring taxonomy | profiling and measurement only; no continuous monitoring |
| Shome et al. 2022 | data smells in public datasets | auditing a public dataset | one dataset audited in depth with an executable contract |
| Herschel et al. 2017 | provenance taxonomy | workflow + data provenance | artifact-level manifests with dual identity (bytes + logical) |
| Ramasso & Saxena 2014 | C-MAPSS method benchmarking | same dataset; concern for valid comparisons | addresses the data-preparation side of comparability, not models |
| Arias Chao et al. 2021 | N-CMAPSS data descriptor | target for out-of-core experiments | converter implemented; real-data experiment pending availability |
