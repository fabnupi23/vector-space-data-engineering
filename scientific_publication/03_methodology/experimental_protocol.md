# Experimental protocol

Command for every experiment: `vsde experiment <EID>` (configuration: `configs/experiments/<eid>_*.yaml`). Output: `experiments/results/<EID>/<UTC timestamp>/` with `experiment.json` (environment, hardware, git commit, config), `metrics.json`, `tables/*.csv`, `figures/*.png`, `log.txt`.

## E1 - Data quality profile (RQ1)
Verify the archive hash; parse all eight files; compute per subset/split rows, units, trajectory lengths, nulls, duplicate keys, constant sensors (std < 1e-9), distinct rounded operating conditions; run the full pipeline and report every contract rule outcome. **Output:** profile table, parse statistics, contract outcomes.

## E2 - Fault-injection detection (RQ2)
Input: real bronze table (265,256 rows). Fault types (see `vsde/faults/inject.py`): `null_value`, `duplicate_row`, `cycle_swap`, `out_of_range`, `unit_change`, `stuck_sensor` (10-cycle freeze), `offset_drift` (+3 standard deviations computed within unit and operating condition; a control that range rules are not expected to catch). Rates: 0.1 %, 1 %, 5 % of rows. Seeds: 0-4. Total 105 trials. Detectors: `adhoc_baseline`, `contract_quarantine` (error rules), `contract_all` (error + warn rules). Ground truth: the set of corrupted row ids (for duplicates, the inserted copies; for stuck runs, all frozen rows except the first, which keeps its true value). **Metrics:** TP, FP, FN, precision, recall per trial; pooled precision/recall per fault x detector.

## E3 - Engines (RQ3)
Workload: the gold transformation (normalisation join, RUL labels, rolling mean and sample std over 30 cycles per trajectory for 12 sensors) implemented in pandas, Polars and DuckDB with equivalence asserted by a test (rtol 1e-9). Inputs: silver table at scale factors 1, 2, 4, 8, 16 (265k-4.2M rows; replicas with offset unit ids and 1e-4 multiplicative noise). 1 warm-up + 5 measured repetitions per engine x scale factor, each in a fresh process. **Metrics:** wall time (read + transform + materialise in memory), peak RSS increment.

## E4 - Storage (RQ4)
Formats: CSV, Parquet snappy, Parquet zstd (level 3), DuckDB native table, PostgreSQL 17 heap table (local throwaway cluster). Scale factors 1, 4, 16. Writes: 5 repetitions. Queries (each 1 warm-up + 5 repetitions): Q1 full-scan aggregate by subset/split; Q2 one-trajectory lookup; Q3 single-column filtered aggregate. File formats are queried by DuckDB; PostgreSQL by itself (reported as a separate system). **Metrics:** bytes on disk (PostgreSQL: `pg_total_relation_size`), write time, query time.

## E5 - Reproducibility (RQ5)
Run the full pipeline 3 times in separate processes with the same configuration; compare byte hashes and logical fingerprints of the 7 output artifacts. Cross-platform: CI runs the pipeline twice on Ubuntu and compares against the Windows fingerprints committed from E5. **Metrics:** number of artifacts with identical bytes / identical content.

## E6 - Lineage overhead (RQ6)
Full pipeline with lineage off vs on; 1 warm-up + 7 repetitions each, fresh processes. **Metrics:** median wall time, overhead in seconds and percent.

## E7 - Out-of-core conversion (RQ7, synthetic)
A 5,000,000-row HDF5 file with the N-CMAPSS dataset layout (47 float64 columns in groups A, W, X_s, X_v, T, Y; random values; size reported in metrics.json) is converted to Parquet with chunk sizes 50k, 250k, 1M and 5M (= whole file) rows; 3 repetitions each. **Metrics:** peak RSS increment, wall time. Expected: memory grows with chunk size, not with file size.

## E8 - N-CMAPSS real files (RQ7)
Protocol: verify the archive, convert each file with the E7-selected chunk size, report rows, time, memory. **Status: NOT YET EXECUTED** - the official download returned HTTP 403 on 2026-12-11.
