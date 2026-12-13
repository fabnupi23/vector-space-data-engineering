# Performance analysis (E3, E4, E6, E7)

This document analyses the four timing experiments, using the reported executions listed in [experimental_results.md](experimental_results.md). Every number is a median over the repetitions of one case, and is taken from the generated tables in [tables/](tables/). Ratios are computed from those medians.

All measurements come from one laptop (Intel Core i7-13700HX, 15.7 GB of RAM, Windows 11) on AC power. Absolute values depend on this machine, so only comparisons within an experiment are interpreted. Differences smaller than about one IQR are not interpreted.

## E3: processing engines

The workload is the same gold transformation in each engine: per-condition z-scores, a trailing rolling mean and standard deviation over 30 cycles, and RUL labels. A test asserts that the three outputs agree within a relative tolerance of 1e-9.

| Scale | Rows | pandas s | Polars s | DuckDB s | pandas / Polars | DuckDB / Polars |
|---|---|---|---|---|---|---|
| x1 | 265,256 | 0.769 | 0.090 | 0.565 | 8.5 | 6.3 |
| x2 | 530,512 | 1.565 | 0.173 | 0.984 | 9.0 | 5.7 |
| x4 | 1,061,024 | 3.120 | 0.314 | 1.518 | 9.9 | 4.8 |
| x8 | 2,122,048 | 6.549 | 0.618 | 3.063 | 10.6 | 5.0 |
| x16 | 4,244,096 | 13.179 | 1.280 | 5.855 | 10.3 | 4.6 |

**Time grows close to linearly with size.** From x1 to x16, the rows grow 16 times, pandas time grows 17.1 times, Polars 14.2 times and DuckDB 10.4 times. DuckDB's sub-linear growth suggests a fixed cost (connection set-up and data transfer into the engine) that is large at small scale. We did not break the time down by phase to confirm this.

**Memory ranks the engines differently.** These are peak-memory increments over the process baseline:

| Scale | pandas MB | Polars MB | DuckDB MB |
|---|---|---|---|
| x1 | 340 | 476 | 481 |
| x8 | 2,892 | 2,803 | 1,982 |
| x16 | 4,825 | 5,432 | 3,576 |

At x16, Polars uses 1.5 times the memory of DuckDB. Its increment (5.4 GB) is already close to the memory that was available during the run (6.0 GB at the lowest point). Polars' lazy streaming mode was not evaluated.

**Measurement stability.** The IQR was at most 3.3% of the median in every case; the largest relative IQR was DuckDB at x8 (0.101 s on 3.063 s). The run-to-run spread is therefore far below the differences between engines.

## E4: storage formats

| Format | Size x16 MiB | Write x16 s | Full-scan aggregate x1 s | Full-scan aggregate x16 s | Unit lookup x1 s | Unit lookup x16 s |
|---|---|---|---|---|---|---|
| CSV | 1,761.8 | 1.387 | 0.183 | 0.749 | 0.179 | 0.748 |
| Parquet snappy | 691.9 | 0.757 | 0.042 | 0.084 | 0.037 | 0.039 |
| Parquet zstd | 596.3 | 0.741 | 0.043 | 0.086 | 0.037 | 0.039 |
| DuckDB | 1,090.5 | 2.478 | 0.039 | 0.086 | 0.035 | 0.036 |
| PostgreSQL 17 | 1,105.3 | 30.480 | 0.156 | 0.628 | 0.145 | 0.406 |

- **Size.** Parquet zstd is 2.95 times smaller than CSV and 1.16 times smaller than Parquet snappy at x16. The ordering is the same at x1 and x4. The scaled tables are near-copies of the original, so compression ratios are optimistic (see [limitations.md](limitations.md)).
- **Write.** PostgreSQL loading takes 41 times as long as Parquet zstd. The time covers serialising the frame to CSV in memory, `COPY` and `ANALYZE`. There is no index, and the server used its default configuration. Writing a DuckDB table took about 3.3 times as long as Parquet at x16; we did not profile where that time goes.
- **Query.** Parquet files (queried through DuckDB) and the DuckDB table answer all three queries in under 0.09 s at every scale. The trajectory lookup is almost flat with size, which is consistent with min/max pruning; we did not verify this with query plans. CSV must parse the whole file on every query, so its times grow with size. PostgreSQL without indexes scans the whole table.

## E6: lineage overhead

| Lineage | Median s | IQR s | n |
|---|---|---|---|
| off | 1.935 | 0.017 | 7 |
| on | 2.715 | 0.035 | 7 |

- **Overhead.** Lineage adds 0.780 s (40.3%), with no measurable change in peak memory: 1,051 MB without lineage against 1,046 MB with it, and an IQR of up to 39 MB.
- **Where the time goes.** The extra time comes mainly from computing two identities per artifact (byte SHA-256 and logical fingerprint); the manifest itself is a small JSON file.
- **Earlier, non-reported batch.** It made 11 fingerprint computations per run instead of 8 and measured 1.16 s (58%). The reduction in computations is deterministic. The difference in time is indicative only, because it comes from a different batch.

## E7: out-of-core conversion (synthetic HDF5)

The input is a synthetic HDF5 file with 5,000,000 rows and 47 float64 columns of random values (1.9 GB). It is not engine data.

| Chunk rows | Median s | Peak RSS increment MB | Memory relative to whole file |
|---|---|---|---|
| 50,000 | 19.26 | 131 | 0.04 |
| 250,000 | 16.07 | 353 | 0.10 |
| 1,000,000 | 8.36 | 1,151 | 0.32 |
| 5,000,000 (whole file) | 8.52 | 3,646 | 1.00 |

- **Memory** follows chunk size. Each 50,000-row chunk holds 18.8 MB of raw float64 values; the measured increment of 131 MB includes reading buffers, Arrow conversion and the Parquet writer.
- **Time** falls as chunks grow, because of a per-chunk cost. One-million-row chunks reach the whole-file time with less than a third of the memory.
- **Real files.** E8 (real N-CMAPSS) is NOT YET EXECUTED. Random values compress worse than real sensor values, so real-data timings and output sizes would differ.

## Discarded timing measurements

Several timing executions were discarded. The causes were:

- running on battery;
- a background application;
- a transient slowdown of the single-threaded engine while the battery recharged.

They are listed in [experiments/results/README.md](../../experiments/results/README.md) and discussed in Section 11.8 of the paper. The battery case shows why recording conditions matters. pandas at x16 measured 43.8 s with an IQR of 0.57 s, which looks precise but is 3.3 times slower than the reported value. The IQR alone would not have revealed it.
