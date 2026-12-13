# Experiment results

One directory per execution: `<EID>/<UTC timestamp>/` with `experiment.json` (command, config, environment, hardware, power state, machine load, git commit), `metrics.json`, `tables/*.csv`, `figures/*.png` and `log.txt`. `<EID>/LATEST` names the execution that the README and the paper report. Nothing here is edited by hand.

## Preliminary vs. reported executions

Every execution is kept, including the ones that are not reported, so that the history of the results is auditable.

| Executions | Status | Why they are not reported |
|---|---|---|
| All executions dated 2026-12-12 before 21:00 UTC | preliminary | Produced before the repository had a git history, so `experiment.json` has no commit (`git_commit: null`). The machine's power state was not recorded, and some of these runs were made on battery power, which throttled the CPU by roughly 2.5x. |
| E5 `20261212T171126Z` | preliminary, **informative** | First reproducibility check: 6/7 artifacts byte-identical, 7/7 logically identical. The `gold` Parquet file differed between runs because row-group boundaries followed the in-memory chunk layout left by parallel operations. Fixed in `vsde.pipeline.run.write_parquet` (rechunk + fixed `row_group_size`). This finding is discussed in the paper. |
| Batch on commit `12e0bca` (2026-12-12, about 21:10–21:35 UTC) | not reported, **informative** | On AC power, but `git_dirty: true` because `scripts/summarize_results.py` was being edited during the run. Its E6 execution (`20261212T212912Z`) is the "before" measurement for the fingerprint-reuse change: 11 fingerprint computations per run, later reduced to 8. |
| Batch on commit `f540a5d` (2026-12-12, about 21:37–22:03 UTC) | not reported | Clean tree, on AC power, but a video game was running in the background (about 2.5 cores busy, 4.7 GB free memory). Timings at scale factor 16 became unstable: the DuckDB median in E3 went from 6.2 s to 12.0 s and its IQR from 0.03 s to 1.5 s. This led to recording machine load with every execution (commit `8e0daa9`). |
| E3, E4, E6, E7 from the first batch on commit `8e0daa9` (2026-12-12 23:43 – 2026-12-13 00:20 UTC) | not reported | Clean tree and idle machine, but the charger was disconnected when E3 started. E3 is about 3x slower from its first repetition (pandas at scale 1: 2.65 s against 0.79 s), and E4–E8 ran entirely on battery (96% → 53%). |
| E3 `20261213T013829Z` (commit `8e0daa9`, AC power) | not reported | Started while the battery was recharging from about 8%. The multithreaded engines were stable, but the single-threaded pandas engine was bimodal: about 3x slower in some repetitions (scale 16: 41.7 s in three repetitions, 13.4 s in two). The machine has a hybrid CPU (performance and efficiency cores), and the probable cause is a change in core placement or power budget. A probe right afterwards showed stable placement on performance cores, so E3 was re-run. |
| Executions named by `LATEST` | **reported** | Produced from commit `8e0daa9` with a clean tree (`git_dirty: false`), with the power state and machine load recorded at start and finish. E1 and E2 ran on AC power. E5 (byte and logical identity) and E8 (not executed) do not depend on timing and are reported from the same batch even though E5 ran on battery. E3, E4, E6 and E7 were re-run on the same commit on AC power on an otherwise idle machine, with a check for AC power before each experiment. |

To regenerate the tables used by the README and `scientific_publication/05_experimental_results`: `python scripts/summarize_results.py`.
