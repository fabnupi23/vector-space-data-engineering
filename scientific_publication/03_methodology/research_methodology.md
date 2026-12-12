# Research methodology

**Type of research.** Design science / experimental software engineering: an artifact (the pipeline) is designed to address a stated problem and evaluated with controlled, repeatable experiments on real data. Quantitative evaluation; no human subjects.

**Design.** Each research question (RQ1-RQ7) maps to one experiment whose configuration is a versioned YAML file in `configs/experiments/`. Protocols were written before execution (this folder) and the code that runs them is part of the repository, so every reported number can be regenerated with one command.

**Data.** Primary: the official NASA C-MAPSS archive (pinned SHA-256). Derived synthetic data is used only where labelled: (a) deterministic scale-up of the real silver table for performance experiments, (b) a random-number HDF5 file in the N-CMAPSS layout for the converter memory experiment, (c) a synthetic archive in C-MAPSS format for automated tests.

**Baselines.**
* Detection (E2): ad hoc notebook cleaning, `df.isna().any(axis=1) | df.duplicated()` in pandas.
* Engines (E3): pandas (the de-facto default).
* Storage (E4): CSV (the format of the source).
* Lineage overhead (E6): the same pipeline with lineage disabled.

**Measurement.** Every timed repetition runs in a fresh Python process (ADR 0006); one warm-up repetition is discarded; medians and inter-quartile ranges are reported; peak memory is sampled every 5 ms via psutil (RSS, including native allocations).

**Validity strategy.** Threats are listed per experiment in `05_experimental_results/limitations.md` and in the paper (Threats to Validity).
