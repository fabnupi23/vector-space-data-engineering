# ADR 0006 - One fresh process per benchmark repetition

**Decision.** `vsde.bench.harness` runs every repetition as `python -m vsde.bench.worker <case>`; the worker samples RSS every 5 ms with psutil during the measured operation. Warm-up repetitions are discarded; summaries use median and IQR.

**Why.** In-process repetition carries allocator state, caches and imported modules from one case to the next, and `tracemalloc` does not see native allocations made by Polars, DuckDB or Arrow.

**Limitations.** Sampling can miss spikes shorter than 5 ms; the OS file cache is warm after the warm-up (deliberately, for all engines alike); timings come from a desktop machine with background activity.
