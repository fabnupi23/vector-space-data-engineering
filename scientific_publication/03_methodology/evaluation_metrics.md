# Evaluation metrics

| Metric | Definition | Used in |
|---|---|---|
| Precision | TP / (TP + FP) over row ids; undefined (NaN) if nothing is flagged | E2 |
| Recall | TP / (TP + FN) | E2 |
| Pooled precision/recall | computed from TP/FP/FN summed over all rates and seeds of a fault x detector | E2 |
| Wall time | `time.perf_counter()` around the measured operation in a fresh process | E3, E4, E6, E7 |
| Peak RSS increment | max sampled RSS during the operation minus RSS just before it (MB) | E3, E4, E6, E7 |
| Size on disk | file size; PostgreSQL `pg_total_relation_size` (table + indexes + TOAST) | E4 |
| Byte identity | equal SHA-256 of the artifact file | E5 |
| Logical identity | equal format-independent fingerprint (`vsde.hashing.frame_fingerprint`) | E5 |
| Overhead | median(lineage on) - median(lineage off), absolute and relative | E6 |

Summaries: median and inter-quartile range (IQR) over repetitions; minimum and maximum are kept in the raw tables.
