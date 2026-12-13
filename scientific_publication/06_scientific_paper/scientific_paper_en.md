---
title: "A Reproducible Data Engineering Pipeline for Aerospace-Related Time Series: Data Quality, Traceability and Processing Trade-offs on NASA C-MAPSS"
author: "Fabián Núñez Pinzón — VECTOR SPACE AI LAB (independent research initiative)"
date: "Technical report, version 0.1.0, December 2026 — not peer reviewed"
---

# A Reproducible Data Engineering Pipeline for Aerospace-Related Time Series: Data Quality, Traceability and Processing Trade-offs on NASA C-MAPSS

**Author.** Fabián Núñez Pinzón, VECTOR SPACE AI LAB (independent research initiative). ORCID: not yet registered.

**Document status.** Technical report, version 0.1.0 (December 2026). It has not been peer reviewed and has not been submitted to any venue. The author has no affiliation with NASA, and this work is not endorsed by NASA or by any other organization.

**Code and results.** https://github.com/fabnupi23/vector-space-data-engineering (MIT licence). No DOI has been assigned yet.

## Abstract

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

## 1. Introduction

Run-to-failure datasets are the usual testbeds for remaining-useful-life (RUL) prediction. NASA's C-MAPSS archive [1] is the most widely used of them. Ramasso and Saxena [3] reviewed more than seventy studies that used it and warned that many reported comparisons are not valid, because the studies differed in subsets, splits and evaluation choices.

Model choice is only part of that variance. Data preparation contributes too, and it is rarely documented:

- how files are parsed;
- which sensors are dropped;
- how normalisation statistics are computed, in particular whether test data leaks into them;
- how RUL labels are built and capped.

Each of these silently changes the data that a model sees.

Data engineering practice offers tools for this problem: declarative data validation [5, 6], provenance capture [11] and columnar storage [17, 18]. These tools are general-purpose. Run-to-failure time series add constraints that concern *order within a trajectory* (cycle sequences, frozen sensors), and we found little evidence of how well such constraints catch realistic defects.

This report describes a reference pipeline for C-MAPSS that makes data preparation explicit, validated, traceable and reproducible, and it measures what that costs. The contributions are engineering contributions with an empirical evaluation; we make no novelty claim for any single technique:

1. An open, tested pipeline with a row-level data contract, quarantine and run manifests.
2. A fault-injection protocol with ground truth for validating run-to-failure data, including a control fault that is designed to be undetectable.
3. An audit of the official archive against its documentation.
4. Measured trade-offs between three engines and five storage options for this workload.
5. A reproducibility analysis that separates byte identity from logical identity, including a non-obvious source of byte-level non-determinism and its fix.

## 2. Research problem

Data preparation for C-MAPSS is usually written ad hoc in notebooks, and it is neither validated nor traceable. Pimentel et al. [15] were able to reproduce only 4.90% to 15.04% of the Jupyter notebooks they mined from GitHub. Gundersen and Kjensmo [13] found that none of 400 AI papers documented every variable needed for reproduction.

For a benchmark used as widely as C-MAPSS, this means that two studies can report results on what is nominally the same data while training on different tables. The problem this report addresses is:

> *How can the ingestion, validation, transformation, storage and processing of a run-to-failure time-series benchmark be made verifiable and reproducible, and what does that cost in detection capability, run time, memory and storage?*

## 3. Research objectives

The general objective is to design, implement and evaluate a reproducible data engineering pipeline for C-MAPSS. Each specific objective maps to a research question (RQ) and an experiment (E):

| ID | Question | Experiment |
|---|---|---|
| RQ1 | What defects and documentation inconsistencies does the official archive contain? | E1 |
| RQ2 | How many more controlled, realistic defects does a row-level contract detect than ad hoc cleaning, and at what false-positive cost? | E2 |
| RQ3 | How do pandas, Polars and DuckDB compare in time and memory on the same transformation as data grows? | E3 |
| RQ4 | How do CSV, Parquet (snappy, zstd), DuckDB and PostgreSQL compare in size, write time and query time? | E4 |
| RQ5 | Are outputs byte-identical and logically identical across repeated runs? | E5 |
| RQ6 | What does lineage capture cost in run time? | E6 |
| RQ7 | Does chunked HDF5 conversion bound peak memory independently of file size? | E7 (synthetic), E8 (real) |

## 4. Related work

**C-MAPSS as a research object.** Saxena et al. [1] describe how the archive was generated. They used the Commercial Modular Aero-Propulsion System Simulation, injected degradation into it, and released 21 of its outputs as "sensors" for the PHM'08 data challenge. Ramasso and Saxena [3] surveyed the literature that used the archive and identified non-comparable evaluation practices. Heimes [4] is an example of a challenge entry; it uses a recurrent neural network. N-CMAPSS [2] extends the setting with flight conditions recorded on real flights and with multi-gigabyte HDF5 files.

**Data validation.** Schelter et al. [5] introduced declarative "unit tests for data", run as aggregation queries on a distributed engine. Breck et al. [6] describe schema-based validation and training/serving skew detection in a production ML platform. Biessmann et al. [7] review automated data validation for ML. Ehrlinger and Wöß [8] surveyed 667 data quality tools and examined 13 of them in depth; they found that widely accepted research concepts are rarely implemented in those tools. Shome et al. [9] catalogued recurring "data smells" in public datasets and related them to technical debt in ML systems [10].

**Provenance and reproducibility.** Herschel et al. [11] classify provenance by its use, its form and where it is captured. The FAIR principles [12] require rich provenance for reuse. Gundersen and Kjensmo [13] and Pimentel et al. [14, 15] document how poorly reproducible AI research and notebooks are in practice.

**Engines and formats.** DuckDB [16] is an embeddable analytical database. Polars [17] is a multithreaded DataFrame engine. Apache Parquet [18] is a columnar file format.

**Position of this work.** The validation systems cited above target generic tabular constraints at scale. To our knowledge, they do not evaluate detection precision and recall against injected faults with known ground truth on a prognostics time series. This work is narrower: one dataset, one machine. It adds order-aware rules, a ground-truth evaluation, and dual identities per artifact. Our literature search was focused, not systematic, so we make no claim of being first.

## 5. Research methodology

The work follows a design-and-evaluate approach. Every experiment is a versioned YAML configuration under `configs/experiments/`, run with `vsde experiment <EID>`. Each execution writes a result directory containing:

- the command, configuration, environment, hardware, power state and git commit;
- headline metrics;
- full result tables, figures and the log.

Nothing in a result directory is written by hand. The tables in this report are generated from those directories by `scripts/summarize_results.py`.

**Timing measurements.** Each repetition runs in a fresh Python process. Peak resident memory is sampled every 5 ms, and we report memory as the peak RSS increment over the process baseline. We report medians with interquartile ranges, after one discarded warm-up run.

**Execution conditions.** Reported executions come from a clean, committed source tree. Every timing measurement was made on AC power on an otherwise idle machine. Executions that did not meet these conditions are kept in the repository but are not reported (see Section 9.4). Random elements (fault positions, synthetic noise) are seeded.

## 6. Dataset description

The C-MAPSS archive (`CMAPSSData.zip`) was downloaded from NASA's open-data portal [19]: 12,425,978 bytes, SHA-256 `74bef434…a5a34f`. Its licence is not stated on the portal, so the archive is not redistributed with this work; the software downloads and verifies it.

The archive contains four subsets, FD001–FD004. They combine one or six operating conditions with one or two fault modes. Each subset has a training split and a test split. Each row is one cycle of one engine unit and holds 26 fields: unit, cycle, three operational settings and 21 sensor values. Training trajectories run to failure. Test trajectories stop earlier, and the true RUL of each test unit is given in a separate file.

E1 profiled the archive:

- 265,256 cycle rows and 707 RUL rows in total.
- Trajectory lengths from 128 to 543 cycles in training and from 19 to 486 cycles in test.
- Six distinct operating conditions overall.
- Constant sensors in the single-condition subsets: FD001 has six (s1, s5, s10, s16, s18, s19) and FD003 has five (the same set without s10).

C-MAPSS is *simulated* data. It is not spacecraft telemetry and it is not operational engine data.

N-CMAPSS [2] was the second planned dataset, with a CC0 1.0 licence according to its data descriptor. The official download returned HTTP 403 during this work (2026-12-11), and no unofficial mirror was used. Experiments on it are therefore reported as NOT YET EXECUTED (E8). Out-of-core behaviour was studied on a synthetic file with the same layout instead (E7).

## 7. Proposed architecture

The pipeline follows a medallion layout (Figure 1):

- **bronze:** every parsed row, typed, in file order, with its source file and line number;
- **quarantine:** rows that fail an error-severity rule, together with the list of rules they failed;
- **silver:** the validated rows plus a discrete operating-condition id;
- **gold:** normalised informative sensors, trailing rolling mean and standard deviation, and RUL labels.

A run manifest records, for every stage, its inputs, outputs and parameters, plus the configuration hash, git commit and environment. For every artifact it records two identities:

- a **byte SHA-256**, which identifies the exact file;
- a **logical fingerprint**, a SHA-256 over a canonical encoding of the column types and values in row order. It does not depend on file format or compression.

The two identities answer different questions. *Is this the same file?* matters for caching and archival. *Is this the same data?* matters for scientific comparison. E5 shows that the two can disagree.

```
CMAPSSData.zip (pinned SHA-256) -> download/verify -> parser -> bronze
bronze -> data contract -> quarantine (error rows)
                        -> silver (+ condition id) -> gold (train-fitted z-scores, rolling stats, RUL)
every artifact -> manifest.json (byte SHA-256 + logical fingerprint, params, config hash, git commit)
manifest -> read-only API -> dashboard
```
*Figure 1. Pipeline overview. A rendered diagram is in `docs/architecture.md`.*

**Data contract.** Rules are declared in YAML and evaluated as vectorised Polars expressions, which produce a per-row list of failed rules:

| Rule | Severity | What it checks |
|---|---|---|
| `not_null` | error | No null in any measurement. |
| `unique` | error | No duplicate (subset, split, unit, cycle) key. |
| `sequence` | error | Cycles inside a trajectory run 1, 2, 3, … in file order. A single swap marks only the rows out of place; it does not cascade to the rest of the trajectory. |
| `range` | error | Value inside the bounds profiled on the training split, widened by a 10% margin. |
| `flatline` | warning | A sensor repeats the same value for at least 8 consecutive cycles. Applied to the 13 sensors that are not constant in any subset and not quantised (s6 and s17). The threshold is above the longest natural run of these sensors in the real data (6 cycles). |

Table-level rules check referential integrity between test units and RUL rows (error) and conformance with the unit counts documented in the readme (warning).

**Leakage control.** Normalisation statistics are computed per (subset, operating condition) on the training split only, and then applied to both splits. A sensor is kept as informative only if its coefficient of variation (std / |mean|) exceeds 1e-4 in every (subset, condition) cell of the training data. A single near-constant cell is enough to drop it.

## 8. Implementation

The implementation is a Python 3.12 package (`vsde`), MIT-licensed. Polars is the reference engine, PyArrow writes Parquet, and Pydantic models the configuration and manifests. The package also provides:

- a Typer command-line interface;
- a read-only FastAPI service and a Streamlit dashboard;
- a Docker image and a Compose stack.

Parquet files are written with zstd (level 3) and a fixed row-group size (Section 10.5).

The gold transformation is implemented three times: in Polars (the reference), in pandas and in DuckDB SQL. A test asserts that the three outputs are equal within a relative tolerance of 1e-9, and the timings in E3 are only meaningful because of that check.

The test suite (pytest, including property-based tests) runs on a synthetic archive in the same format, which is clearly labelled as synthetic. Tests marked `real_data` run when the real archive is present. Continuous integration runs ruff, strict mypy, the test suite, pip-audit and a Docker smoke test. It also runs the pipeline twice on the real archive, compares the manifests, and reports agreement with the fingerprints recorded on Windows.

## 9. Experimental design

### 9.1 Archive audit (E1)

E1 parses all eight files, profiles them per subset and split, checks the profile against the readme, and runs the full contract.

### 9.2 Fault detection (E2)

E2 injects seven fault types into the real bronze table, with known ground truth:

| Fault | What is injected |
|---|---|
| `null_value` | A missing measurement. |
| `duplicate_row` | A copied row. |
| `cycle_swap` | Two adjacent cycles exchanged. |
| `out_of_range` | A value moved five observed ranges above the sensor's maximum. |
| `unit_change` | A temperature reading converted from °R to K (×5/9), as in a unit-conversion error. |
| `stuck_sensor` | A sensor frozen for 10 cycles. |
| `offset_drift` | A shift of +3 standard deviations, with the deviation computed within (unit, operating condition). |

`offset_drift` is a control. Its values stay inside the training range, so row rules are not expected to catch it.

Each fault is injected at three rates (0.1%, 1% and 5% of rows) with five seeds, for 105 trials in total. Three detectors are compared:

- **`adhoc_baseline`:** the checks typical of notebook cleaning, `df.isna().any(axis=1) | df.duplicated()` in pandas, which flag rows with a null measurement and rows that duplicate an earlier row;
- **`contract_quarantine`:** the error-severity rules only;
- **`contract_all`:** the error and warning rules.

We report TP, FP, FN, precision and recall, pooled over trials.

### 9.3 Engines, storage, lineage and out-of-core processing (E3, E4, E6, E7)

**E3 (engines).** The gold transformation runs in each engine on the silver table at scale factors 1, 2, 4, 8 and 16 (265k to 4.2M rows). The scaled tables are made of replicas with offset unit ids and 1e-4 multiplicative noise. Each case has one warm-up and five measured repetitions.

**E4 (storage).** The silver table is written as CSV, Parquet with snappy, Parquet with zstd, a DuckDB table, and a PostgreSQL 17 table on a local throwaway cluster, at scale factors 1, 4 and 16. Three queries are run against each format: a full-scan aggregate, a lookup of one trajectory, and a single-column filtered aggregate. File formats are queried through DuckDB; PostgreSQL is queried directly. Each case has five repetitions, and query cases also have one warm-up. Size on disk for PostgreSQL is the total relation size.

**E6 (lineage).** The full pipeline runs with lineage capture switched off and on, with seven repetitions each.

**E7 (out-of-core conversion).** A synthetic HDF5 file of 5,000,000 rows with the N-CMAPSS layout (47 float64 columns of random values) is converted to Parquet with chunk sizes from 50k rows up to the whole file, with three repetitions each.

### 9.4 Reproducibility (E5) and execution conditions

E5 runs the full pipeline three times in separate processes and compares the byte hash and logical fingerprint of each of the seven output artifacts.

**Hardware.** All experiments ran on one laptop: Intel Core i7-13700HX, a hybrid CPU with 8 performance and 8 efficiency cores (24 logical cores), 15.7 GB of RAM, Windows 11, Python 3.12.

**Power state.** During development we noticed that some preliminary runs were about 2.5 times slower in every pipeline stage, including stages whose code had not changed. The laptop was running on battery and throttling its CPU. The software now records the power state at the start and end of every execution. Only executions on AC power from a committed, clean tree are reported here. The preliminary executions are kept in the repository and labelled as such.

**Machine load.** One later batch, run on AC power from a clean tree, still showed unstable timings at scale factor 16: the DuckDB median almost doubled (12.0 s against 6.2 s), its IQR grew about fiftyfold, and its time rose from one repetition to the next. A video game had been left running in the background. It used about 2.5 cores and left 4.7 GB of free memory, while one scale-16 case needs 3.5–5 GB. Since then every execution also records, at its start and end, the total CPU use, the available memory and the busiest other processes. That batch is kept in the repository but not reported. All reported executions come from one commit (`8e0daa9`) with a clean tree. The timing experiments (E3, E4, E6, E7) ran on AC power, with a check for AC power before each of them, and with no user applications open. Windows background services were still active: the busiest of them, the .NET optimisation service (`mscorsvw.exe`), used up to about one of the 24 logical cores. The source line under each table reports the busiest other process. A first batch on that commit lost AC power when E3 started, so its timing experiments were discarded and re-run; its E1, E2, E5 and E8 executions are reported. The first re-run of E3 showed a transient bimodal slowdown of the pandas engine (Section 11.8) and was repeated once more. E5 measures identity, not time, so it does not depend on the power state, although it ran on battery. `experiments/results/README.md` lists every batch and why it is or is not reported.

## 10. Results

All tables in this section are generated from the result directories they cite.

### 10.1 Archive audit (E1)

<!-- RESULT:E1:START -->
| measure | value |
|---|---|
| rows parsed | 265,256 |
| parse issues | 0 |
| lines with trailing whitespace | 265,256 |
| null values / duplicate keys | 0 / 0 |
| rows quarantined | 0 |
| RUL rows | 707 |
| operating conditions (all subsets) | 6 |
| unit counts differing from the readme | FD004 train: documented 248, observed 249; FD004 test: documented 249, observed 248 |
| informative sensors kept in gold | s2, s3, s4, s7, s9, s11, s12, s14, s15, s17, s20, s21 |

*Source: `experiments/results/E1/20261212T234109Z` (on AC power; min. available RAM 5.0 GB; busiest other process: claude.exe at 60% of one core)*
<!-- RESULT:E1:END -->

### 10.2 Fault detection (E2)

*Table: pooled recall / precision per fault type and detector. n/a = no positive predictions.*

<!-- RESULT:E2:START -->
Rates [0.001, 0.01, 0.05], seeds [0, 1, 2, 3, 4]. `contract_quarantine` = error rules only; `contract_all` = error + warning rules.

| fault | adhoc_baseline | contract_quarantine | contract_all |
|---|---|---|---|
| cycle_swap | 0.0000 / n/a | 1.0000 / 1.0000 | 1.0000 / 1.0000 |
| duplicate_row | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 0.9999 |
| null_value | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 |
| offset_drift | 0.0000 / n/a | 0.0078 / 1.0000 | 0.0078 / 1.0000 |
| out_of_range | 0.0000 / n/a | 1.0000 / 1.0000 | 1.0000 / 1.0000 |
| stuck_sensor | 0.0000 / n/a | 0.0000 / n/a | 1.0000 / 0.8993 |
| unit_change | 0.0000 / n/a | 1.0000 / 1.0000 | 1.0000 / 1.0000 |

*Source: `experiments/results/E2/20261212T234130Z` (on AC power; min. available RAM 4.8 GB; busiest other process: System at 22% of one core)*
<!-- RESULT:E2:END -->

### 10.3 Processing engines (E3)

<!-- RESULT:E3:START -->
| scale | duckdb | pandas | polars |
|---|---|---|---|
| x1 | 0.565 s / 481 MB | 0.769 s / 340 MB | 0.090 s / 476 MB |
| x2 | 0.984 s / 741 MB | 1.565 s / 783 MB | 0.173 s / 907 MB |
| x4 | 1.518 s / 1205 MB | 3.120 s / 1482 MB | 0.314 s / 1612 MB |
| x8 | 3.063 s / 1982 MB | 6.549 s / 2892 MB | 0.618 s / 2803 MB |
| x16 | 5.855 s / 3576 MB | 13.179 s / 4825 MB | 1.280 s / 5432 MB |

*Source: `experiments/results/E3/20261213T020227Z` (on AC power; min. available RAM 6.0 GB; busiest other process: mscorsvw.exe at 94% of one core)*
<!-- RESULT:E3:END -->

### 10.4 Storage formats (E4)

<!-- RESULT:E4:START -->
| scale | format | size MiB | write s | Q1 s | Q2 s | Q3 s |
|---|---|---|---|---|---|---|
| x1 | csv | 51.1 | 0.087 | 0.1829 | 0.1789 | 0.1756 |
| x1 | duckdb | 16.5 | 0.490 | 0.0390 | 0.0347 | 0.0347 |
| x1 | parquet_snappy | 18.0 | 0.051 | 0.0416 | 0.0366 | 0.0360 |
| x1 | parquet_zstd | 10.1 | 0.055 | 0.0432 | 0.0367 | 0.0367 |
| x1 | postgres | 69.3 | 1.572 | 0.1564 | 0.1451 | 0.1455 |
| x4 | csv | 393.0 | 0.255 | 0.2681 | 0.2588 | 0.2532 |
| x4 | duckdb | 221.8 | 0.857 | 0.0474 | 0.0347 | 0.0380 |
| x4 | parquet_snappy | 152.8 | 0.163 | 0.0496 | 0.0367 | 0.0383 |
| x4 | parquet_zstd | 127.4 | 0.171 | 0.0511 | 0.0374 | 0.0399 |
| x4 | postgres | 276.8 | 7.075 | 0.2475 | 0.2136 | 0.2308 |
| x16 | csv | 1761.8 | 1.387 | 0.7488 | 0.7480 | 0.6645 |
| x16 | duckdb | 1090.5 | 2.478 | 0.0862 | 0.0360 | 0.0504 |
| x16 | parquet_snappy | 691.9 | 0.757 | 0.0836 | 0.0386 | 0.0485 |
| x16 | parquet_zstd | 596.3 | 0.741 | 0.0861 | 0.0385 | 0.0515 |
| x16 | postgres | 1105.3 | 30.480 | 0.6284 | 0.4056 | 0.4321 |

Q1 = `q1_aggregate`; Q2 = `q2_unit_lookup`; Q3 = `q3_filter_single_column`.

*Source: `experiments/results/E4/20261213T014952Z` (on AC power; min. available RAM 6.2 GB; busiest other process: mscorsvw.exe at 92% of one core)*
<!-- RESULT:E4:END -->

### 10.5 Reproducibility (E5)

<!-- RESULT:E5:START -->
7/7 artifacts byte-identical, 7/7 logically identical.

| artifact | rows | identical bytes | identical content |
|---|---|---|---|
| bronze | 265,256 | yes | yes |
| rul | 707 | yes | yes |
| quarantine | 0 | yes | yes |
| silver | 265,256 | yes | yes |
| conditions | 6 | yes | yes |
| gold | 265,256 | yes | yes |
| normalization | 14 | yes | yes |

*Source: `experiments/results/E5/20261213T001139Z` (on battery; this experiment does not measure time; min. available RAM 6.4 GB; busiest other process: svchost.exe at 36% of one core)*
<!-- RESULT:E5:END -->

### 10.6 Lineage overhead (E6)

<!-- RESULT:E6:START -->
| lineage | median s | IQR s | n |
|---|---|---|---|
| false | 1.935 | 0.017 | 7 |
| true | 2.715 | 0.035 | 7 |

Overhead: 0.780 s (40.3 %) of the median full-pipeline time.

*Source: `experiments/results/E6/20261213T015656Z` (on AC power; min. available RAM 6.3 GB; busiest other process: mscorsvw.exe at 99% of one core)*
<!-- RESULT:E6:END -->

### 10.7 Out-of-core conversion (E7) and N-CMAPSS (E8)

<!-- RESULT:E7:START -->
| chunk_rows | median wall s | median peak RSS increment MB |
|---|---|---|
| 50,000 | 19.26 | 131 |
| 250,000 | 16.07 | 353 |
| 1,000,000 | 8.36 | 1151 |
| 5,000,000 | 8.52 | 3646 |

*Source: `experiments/results/E7/20261213T015748Z` (on AC power; min. available RAM 6.3 GB; busiest other process: mscorsvw.exe at 92% of one core)*
<!-- RESULT:E7:END -->

<!-- RESULT:E8:START -->
**NOT YET EXECUTED** - UNAVAILABLE - official download returned HTTP 403 on 2026-12-11

*Source: `experiments/results/E8/20261213T001956Z` (on battery; this experiment does not measure time; min. available RAM 6.5 GB; busiest other process: chrome.exe at 22% of one core)*
<!-- RESULT:E8:END -->

## 11. Discussion

The discussion follows the research questions. Each statement refers to the tables in Section 10; numbers are medians.

### 11.1 The archive is clean; its documentation is not (RQ1)

E1 found no row-level defect in the official archive: no parse issues, no nulls, no duplicate keys, and no row quarantined by the contract. The only formatting quirk is trailing whitespace on every line, which a strict whitespace-delimited parser has to tolerate. The one inconsistency is in the readme, which swaps the unit counts of FD004 (train: 248 documented, 249 observed; test: 249 documented, 248 observed).

This has two consequences. First, a pipeline that treated the documented unit counts as a hard constraint would reject the official data; we therefore keep that check as a warning and report it. Second, if the raw rows are clean, the preparation differences that make C-MAPSS results hard to compare [3] come from *choices*: which sensors are kept, how normalisation is scoped, and how RUL is capped. Data cleaning does not explain them. This is why the pipeline records those choices, with the configuration hash, in every run manifest.

### 11.2 What row rules catch, and what they cannot (RQ2)

The ad hoc baseline detected two of the seven fault types (null values and duplicate rows). The contract detected four more:

- `cycle_swap`, `out_of_range` and `unit_change` with the error rules, all at recall and precision 1.0;
- `stuck_sensor` with the warning rule `flatline`, at recall 1.0 and precision 0.899.

Two of these four faults (`cycle_swap` and `stuck_sensor`) are invisible when each row is checked on its own: every row of a swapped pair or of a frozen run is individually plausible. They are only detectable with rules that look at *order within a trajectory*. This is the main argument for order-aware rules in run-to-failure data.

The precision of `flatline` is bounded by the fault definition, not by noise. The first row of a frozen run still holds the sensor's true value, so the injector does not count it as corrupted, but it is part of the run of identical values that the rule flags. That accounts for 8,995 of the 9,065 false positives (one per injected run); the remaining 70 were not analysed individually. Reporting the run, rather than individual rows, would be the natural fix for a user-facing tool.

The control fault behaved as intended. A drift of +3 standard deviations within (unit, operating condition) stays inside the accepted range (the training range plus a 10% margin) for 99.2% of the affected rows, so row rules cannot see it. Faults of this kind need distribution-level checks, which this contract does not implement (Section 15).

### 11.3 Engines: speed and memory pull in different directions (RQ3)

On the same verified transformation, Polars was the fastest engine at every scale: 1.28 s at scale 16 (4.2 million rows), against 5.85 s for DuckDB (4.6 times slower) and 13.18 s for pandas (10.3 times slower). All three scaled close to linearly between scale 1 and scale 16.

Memory ranked differently. At scales 8 and 16, DuckDB had the smallest peak-memory increment (3,576 MB at scale 16), followed by pandas (4,825 MB) and Polars (5,432 MB). On a 15.7 GB machine, the fastest engine is therefore also the first to approach the memory limit as data grows. For this workload, the choice between Polars and DuckDB is a trade-off between time and memory, and pandas is dominated on time by both.

These results describe our three implementations of one transformation, run in-memory (eager) on one machine. They should not be read as a general ranking of the engines.

### 11.4 Storage: columnar formats win, but not for the same reason everywhere (RQ4)

Parquet with zstd was the smallest format at every scale: 596 MiB at scale 16, 2.95 times smaller than CSV and 16% smaller than Parquet with snappy. The replicated tables compress better than new data would (Section 12), so the absolute ratios are optimistic, but the ordering was the same at all three scales.

Write cost separated the options more than size did. At scale 16, both Parquet variants were written in about 0.75 s, CSV in 1.39 s, a DuckDB table in 2.48 s, and the PostgreSQL table in 30.5 s, 41 times the Parquet time. The PostgreSQL figure includes serialising the frame to CSV, `COPY` and `ANALYZE`; the table has no index, and the server ran with its default configuration.

For queries, Parquet and DuckDB answered all three in 0.04–0.09 s at every scale. The lookup of one trajectory took almost the same time at scale 1 and scale 16 (0.037 s and 0.039 s for Parquet with zstd), which is consistent with pruning by row-group or zone-map statistics. We did not instrument the engines to confirm it. CSV and PostgreSQL query times grew with the data.

For an analytical, write-once workload like this one, Parquet with zstd is the best default among the options tested. PostgreSQL is not the right tool for this workload as configured here; a fair comparison of transactional databases would need indexes and tuning, which were out of scope.

### 11.5 Byte identity is a property of the writer, not of the data (RQ5)

With the Parquet writer's layout pinned (Section 8), all seven artifacts were byte-identical and logically identical across three runs. The more instructive result is the preliminary one: before the fix, the gold table had identical values in every run but different bytes. Its Parquet row-group boundaries followed the in-memory chunk layout that Polars leaves after parallel operations, and that layout is not fixed from run to run.

Recording both identities is what made the problem diagnosable. A byte hash alone would have reported a non-reproducible output, which was false for the data. A logical fingerprint alone would have hidden a real problem for caching and archival, where the file itself is the unit. We draw two practical lessons:

- A reproducibility check should state which identity it tests.
- Byte identity of columnar files requires the writer's layout to be pinned explicitly. Here that meant rechunking and a fixed row-group size.

### 11.6 Lineage costs real time at this scale (RQ6)

Lineage capture added 0.78 s to a 1.94 s pipeline, an overhead of 40%, with no measurable change in peak memory. The cost is dominated by hashing every artifact twice, once over its bytes and once over its logical content.

Before inputs reused the fingerprints already computed for outputs, a run made 11 fingerprint computations instead of 8. The earlier measurement, from a batch that is not reported, showed an overhead of 1.16 s (58%). That figure comes from a different batch, so we treat the reduction to 8 computations, which is deterministic, as the established result and the time saving as indicative.

In absolute terms, under a second per run is affordable for a dataset of this size. The relative figure is high because the pipeline itself is fast, and the hashing cost grows linearly with data size. For larger data, sampling-based or incremental fingerprints would be worth evaluating.

### 11.7 Chunked conversion bounds memory (RQ7, partially)

On the synthetic 1.9 GB HDF5 file, the peak-memory increment followed the chunk size, not the file size: 131 MB with 50,000-row chunks against 3,646 MB when converting the whole file at once. Time moved in the opposite direction, because small chunks pay a per-chunk cost (19.3 s against 8.5 s). Chunks of one million rows matched the whole-file time (8.4 s) with less than a third of its memory, so a moderate chunk size gives most of the memory saving at no time cost.

This answers RQ7 for the synthetic file only. The values are random, and the real N-CMAPSS files (E8) could not be obtained.

### 11.8 Measurement conditions on a laptop are a methodological result in their own right

Three batches of timing measurements were discarded during this work, each for a different reason:

- the laptop running on battery;
- a background application using about 2.5 cores;
- a transient bimodal slowdown of the single-threaded engine while the battery recharged from 8%.

The battery confound is the important case, because dispersion statistics do not reveal it. In the discarded batch, pandas at scale 16 had a median of 43.8 s with an IQR of 0.57 s: precise, and 3.3 times slower than under the reported conditions. A uniform slowdown leaves the IQR small. Only recorded conditions, or a comparison against a reference run, expose it.

We therefore record the power state and the machine load with every execution, and we keep the discarded batches in the repository with the reason for discarding them. We recommend the same for benchmarks run on personal hardware.

## 12. Limitations

- **Simulated data.** C-MAPSS is simulated. The findings describe the pipeline and this archive, not real engines or spacecraft.
- **One machine, one operating system.** Absolute times and memory figures depend on the machine, so only relative behaviour within an experiment is interpreted. Cross-platform byte identity is checked in CI but is not part of the reported results.
- **Synthetic faults.** The fault models are synthetic and the rates are chosen, not observed. Detection rates describe these fault definitions; they do not predict field performance.
- **Synthetic scale-up.** The scaled-up tables in E3 and E4 are replicas with small noise. Their value distribution is narrower than that of genuinely new data, which may favour compression in E4.
- **Missing dataset.** N-CMAPSS could not be obtained (E8, NOT YET EXECUTED). E7 uses random values, which compress worse than real sensor data.
- **Literature search.** The literature search was focused, not systematic.

## 13. Threats to validity

**Internal validity.** Measurement noise is reduced by process isolation, warm-up runs and medians; IQRs are reported. Two confounds found during this work, the power state and other load on the machine (Section 9.4), are controlled by recording both with every execution and reporting only executions on AC power on an otherwise idle machine. Background operating-system activity cannot be removed entirely; it is recorded, and its effect is visible in the IQRs. The equivalence test across engines protects E3 against comparing transformations that differ.

**Construct validity.** The ad hoc baseline in E2 is our own representation of typical notebook cleaning. A different baseline would give different gaps. Recall for `stuck_sensor` depends on the flatline threshold, which was tuned on the same real data, although on natural runs rather than on injected faults.

**External validity.** We studied one dataset of moderate size on a single node. The engine ranking in E3 may change for other transformations, for larger-than-memory data, or on other hardware.

**Conclusion validity.** Five repetitions per case are enough to report medians and IQRs, but not to test small differences formally. Differences within roughly one IQR are not interpreted.

## 14. Conclusions

This report presented an open, tested data engineering pipeline for the NASA C-MAPSS benchmark and evaluated it with eight experiments, seven of which were executed. The answers to the research questions are:

1. **RQ1.** The official archive is clean at row level. Its readme swaps the unit counts of FD004.
2. **RQ2.** A row-level contract with order-aware rules detected six of seven injected fault types, against two for typical ad hoc cleaning. Five were detected at precision 1.0 (0.9999 for duplicates with warning rules) and the stuck sensor at 0.899, a limit set by the fault definition. The subtle drift used as a control stayed undetected, as designed.
3. **RQ3.** On the same verified transformation, Polars was about 10 times faster than pandas and 4.6 times faster than DuckDB at 4.2 million rows. DuckDB used the least memory at the two largest scales.
4. **RQ4.** Parquet with zstd was the smallest format at every scale and among the fastest to write and query. PostgreSQL, as configured here, was 41 times slower to load at the largest scale.
5. **RQ5.** After pinning the Parquet writer's row-group layout, all seven artifacts were byte-identical and logically identical across runs. Before that, values were reproducible but bytes were not.
6. **RQ6.** Lineage capture cost 0.78 s (40%) of a 1.94 s pipeline.
7. **RQ7.** On a synthetic file, chunked HDF5 conversion bounded peak memory by chunk size. The experiment on real N-CMAPSS data (E8) is NOT YET EXECUTED, because the official download was unavailable.

Beyond the individual answers, the work shows that making preparation explicit (contracts, manifests and dual identities) is affordable at this scale, and that it surfaces problems that would otherwise pass unnoticed: a documentation error in the benchmark, a hidden source of byte-level non-determinism, and confounded timing measurements.

All results come from simulated data and one machine. They support relative statements about this pipeline and this archive, not claims about operational engines or spacecraft.

## 15. Future work

- Run E8 once the official N-CMAPSS distribution is reachable again.
- Repeat E3–E6 on Linux and macOS, and on a second machine.
- Compare the contract engine with an established validation library on the same fault protocol.
- Study distribution-level checks (drift detection) for faults such as `offset_drift` that row rules cannot detect.
- Measure the effect of preparation choices (sensor selection, normalisation scope, RUL cap) on a fixed downstream model, to quantify how much preparation variance contributes to non-comparable results.

## Data and code availability

The code, configurations, result directories and this report are available at https://github.com/fabnupi23/vector-space-data-engineering under the MIT licence. The C-MAPSS archive is not redistributed. It is available from NASA's open-data portal [19], and the software verifies its SHA-256.

## Acknowledgments

The author thanks the NASA Prognostics Center of Excellence for making the C-MAPSS data publicly available, and the maintainers of the open-source projects this work builds on (Python, Polars, DuckDB, Apache Arrow and Parquet, pandas, PostgreSQL, FastAPI, Streamlit, pytest).

Software development, experiment execution and drafting were assisted by an AI coding assistant (Claude, Anthropic) under the author's direction. The author is responsible for the content.

This work received no external funding. The author declares no competing interests. This acknowledgment does not imply endorsement by any of the organizations named.

## References

[1] A. Saxena, K. Goebel, D. Simon and N. Eklund, "Damage propagation modeling for aircraft engine run-to-failure simulation," in *2008 International Conference on Prognostics and Health Management*, IEEE, 2008. doi:10.1109/PHM.2008.4711414

[2] M. Arias Chao, C. Kulkarni, K. Goebel and O. Fink, "Aircraft Engine Run-to-Failure Dataset under Real Flight Conditions for Prognostics and Diagnostics," *Data*, 6(1):5, 2021. doi:10.3390/data6010005

[3] E. Ramasso and A. Saxena, "Performance Benchmarking and Analysis of Prognostic Methods for CMAPSS Datasets," *International Journal of Prognostics and Health Management*, 5(2), 2014. doi:10.36001/ijphm.2014.v5i2.2236

[4] F. O. Heimes, "Recurrent neural networks for remaining useful life estimation," in *2008 International Conference on Prognostics and Health Management*, IEEE, 2008, pp. 1–6. doi:10.1109/PHM.2008.4711422

[5] S. Schelter, D. Lange, P. Schmidt, M. Celikel, F. Biessmann and A. Grafberger, "Automating Large-Scale Data Quality Verification," *Proceedings of the VLDB Endowment*, 11(12):1781–1794, 2018. doi:10.14778/3229863.3229867

[6] E. Breck, N. Polyzotis, S. Roy, S. E. Whang and M. Zinkevich, "Data Validation for Machine Learning," in *Proceedings of Machine Learning and Systems (MLSys / SysML 2019)*, 2019. https://proceedings.mlsys.org/paper_files/paper/2019

[7] F. Biessmann, J. Golebiowski, T. Rukat, D. Lange and P. Schmidt, "Automated Data Validation in Machine Learning Systems," *Bulletin of the IEEE Computer Society Technical Committee on Data Engineering*, 44(1):51–65, 2021.

[8] L. Ehrlinger and W. Wöß, "A Survey of Data Quality Measurement and Monitoring Tools," *Frontiers in Big Data*, 5:850611, 2022. doi:10.3389/fdata.2022.850611

[9] A. Shome, L. Cruz and A. van Deursen, "Data Smells in Public Datasets," in *Proceedings of the 1st International Conference on AI Engineering (CAIN '22)*, pp. 205–216, ACM, 2022. doi:10.1145/3522664.3528621

[10] D. Sculley et al., "Hidden Technical Debt in Machine Learning Systems," in *Advances in Neural Information Processing Systems 28*, pp. 2503–2511, 2015.

[11] M. Herschel, R. Diestelkämper and H. Ben Lahmar, "A survey on provenance: What for? What form? What from?," *The VLDB Journal*, 26(6):881–906, 2017. doi:10.1007/s00778-017-0486-1

[12] M. D. Wilkinson et al., "The FAIR Guiding Principles for scientific data management and stewardship," *Scientific Data*, 3:160018, 2016. doi:10.1038/sdata.2016.18

[13] O. E. Gundersen and S. Kjensmo, "State of the Art: Reproducibility in Artificial Intelligence," in *Proceedings of the AAAI Conference on Artificial Intelligence*, 32(1):1644–1651, 2018. doi:10.1609/aaai.v32i1.11503

[14] J. F. Pimentel, L. Murta, V. Braganholo and J. Freire, "A Large-Scale Study About Quality and Reproducibility of Jupyter Notebooks," in *Proceedings of the 16th International Conference on Mining Software Repositories (MSR)*, 2019. https://leomurta.github.io/papers/pimentel2019a.pdf

[15] J. F. Pimentel, L. Murta, V. Braganholo and J. Freire, "Understanding and improving the quality and reproducibility of Jupyter notebooks," *Empirical Software Engineering*, 2021. doi:10.1007/s10664-021-09961-9

[16] M. Raasveldt and H. Mühleisen, "DuckDB: an Embeddable Analytical Database," in *Proceedings of the 2019 International Conference on Management of Data (SIGMOD)*, ACM, 2019. doi:10.1145/3299869.3320212

[17] R. Vink et al., "Polars: DataFrames powered by a multithreaded, vectorized query engine," software, version 2.2.0 used in this work. https://pola.rs

[18] Apache Software Foundation, "Apache Parquet Format Specification." https://parquet.apache.org/docs/file-format/

[19] NASA Prognostics Center of Excellence, "CMAPSS Jet Engine Simulated Data," NASA Open Data Portal. https://data.nasa.gov/dataset/cmapss-jet-engine-simulated-data (accessed 2026-12-11).
