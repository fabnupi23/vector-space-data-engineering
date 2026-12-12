# Expected contributions

The contributions are engineering contributions with empirical evaluation. No claim of novelty is made for any single technique (contracts, lineage, columnar storage are established); see `02_literature_review/research_gap_analysis.md`.

1. **An open, tested reference pipeline for C-MAPSS** with a row-level data contract, quarantine and run manifests (MIT licence).
2. **A fault-injection protocol with ground truth** for evaluating validation layers on run-to-failure time series, including a deliberately undetectable control fault to expose limits.
3. **A documented audit of the official archive** (format quirks and documentation inconsistencies) as a reusable data card.
4. **Measured trade-offs** between three engines and five storage options for this workload on commodity hardware, with raw measurements published.
5. **A reproducibility check** distinguishing byte identity from logical identity within and across operating systems.
