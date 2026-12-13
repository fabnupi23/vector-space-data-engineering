# Limitations of the experimental results

These limitations apply to the results in this folder. Sections 12 and 13 of the paper cover them more fully; this list adds the details that matter when reusing the tables.

## Data

- **Simulated data.** C-MAPSS is simulated turbofan degradation data. It is not operational engine data or spacecraft telemetry, and no result here is a claim about real engines.
- **E8 not executed.** N-CMAPSS, the real-flight-conditions dataset, could not be downloaded (HTTP 403 from the official source on 2026-12-11). E8 is reported as NOT YET EXECUTED. E7 uses a synthetic file with the same layout and random values. Random values compress worse than sensor data, and they have no structure across time.
- **Scaled tables.** The tables at scale factors 2–16 in E3 and E4 are replicas of the real table, with offset unit ids and 1e-4 multiplicative noise. They are less diverse than new data would be. The compression ratios in E4 are therefore optimistic, and engines that benefit from repeated values may look better than they would on new data.

## Fault detection (E2)

- **Synthetic faults.** The seven fault types are synthetic, and their rates (0.1%, 1% and 5%) were chosen, not observed. Recall and precision describe these fault definitions, not field performance.
- **Baseline.** The ad hoc baseline (`isna().any(axis=1) | duplicated()`) is our own representation of typical notebook cleaning. A more thorough baseline would close part of the gap.
- **Tuned threshold.** The `flatline` threshold (8 cycles) was tuned on the same real data, using the longest natural run of the sensors (6 cycles). It was not tuned on the injected faults.
- **Precision limit.** The precision of `stuck_sensor` is capped near 0.9 by design: the rule flags the first row of a frozen run, which still holds the true value. Of the 9,065 false positives, 8,995 are such first rows. The other 70 were not analysed individually.

## Timing and memory (E3, E4, E6, E7)

- **One machine.** All timings come from one laptop: Intel Core i7-13700HX, a hybrid CPU with performance and efficiency cores, 15.7 GB of RAM, Windows 11. Absolute numbers do not transfer to other machines. Rankings may also change on other hardware, other operating systems or other transformations.
- **Background load.** The measurements ran on AC power with no user applications open. Windows background services were still active; the busiest, `mscorsvw.exe`, used up to about one of the 24 logical cores. The busiest other process is reported under every table.
- **Hybrid CPU.** On a hybrid CPU, the operating system decides which core type runs a single-threaded process. One discarded E3 execution showed a transient threefold slowdown of the pandas engine in some repetitions. The reported execution showed no such effect, with a relative IQR of at most 3.3%, but processes were not pinned to cores.
- **Repetitions.** There are five repetitions per case (three in E7, seven in E6). That is enough to report a median and an IQR, but not to test small differences formally.
- **Memory measurement.** Peak memory is sampled every 5 ms. Allocations shorter than one sampling interval can be missed.
- **PostgreSQL configuration.** PostgreSQL ran with its default configuration and no indexes, as an example of loading analytical data into a general-purpose transactional database. With indexes or tuning its query times would differ. Its write time includes serialising the data to CSV in memory.
- **Implementations, not engines.** E3 measures our implementation of one transformation in each engine, run eagerly in memory. Polars' streaming mode and DuckDB's out-of-core execution were not evaluated.

## Reproducibility (E5)

- **One platform.** Byte and logical identity were verified across three runs on one Windows machine. Continuous integration compares fingerprints on Linux, but that comparison is not part of the reported results.
- **Library versions.** Byte identity depends on library versions. Another Polars or PyArrow version may write different bytes for the same data. The logical fingerprint is designed to stay stable in that case.
