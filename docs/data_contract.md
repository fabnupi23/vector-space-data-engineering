# Data contract `cmapss-bronze` v1

Source of truth: [`configs/contracts/cmapss.yaml`](../configs/contracts/cmapss.yaml) and
[`configs/contracts/cmapss_bounds.yaml`](../configs/contracts/cmapss_bounds.yaml) (generated).

## Schema (checked before any rule; a violation aborts the run)

`subset` (str), `split` (str), `source_file` (str), `source_line` (int32), `unit` (int32),
`cycle` (int32), `op1..op3` (float64), `s1..s21` (float64). Missing, extra or mistyped
columns raise `SchemaError`.

## Row rules

| id | kind | severity | rule | threshold rationale |
|---|---|---|---|---|
| `not_null` | not_null | error | settings and sensors present and not NaN | - |
| `unique_key` | unique | error | (subset, split, unit, cycle) unique; later repeats flagged | the key identifies one snapshot |
| `cycle_sequence` | sequence | error | cycle = 1, 2, 3, ... in file order per trajectory | position counted among first-distinct keys, so a duplicate does not shift every later row |
| `value_range` | range | error | value inside per-subset bounds | bounds = train-split min/max widened by 10 % of the range + 1e-3*max(1,abs(value)) |
| `flatline` | flatline | warn | >= 8 identical consecutive values of a continuous sensor | longest natural run on the real data is 6 (s8, s13); s6 and s17 are quantised (natural runs up to 276 and 12) and excluded |

`error` rows go to quarantine; `warn` rows stay and are reported.

## Table rules

| id | severity | rule |
|---|---|---|
| `documented_unit_counts` | warn | units per subset/split equal the counts stated in the dataset readme |
| `rul_coverage` | error | every test unit has exactly one RUL value and vice versa |

On the real archive `documented_unit_counts` reports two mismatches: the readme states
FD004 train = 248 / test = 249 units, the files contain 249 / 248 (and `RUL_FD004.txt` has
248 lines). The files are treated as ground truth.

## Known limitations

* Range bounds are **data-derived**, not physical limits. They catch gross errors and unit
  changes; they cannot catch plausible in-range errors (see E2, `offset_drift`).
* The flatline threshold was chosen after looking at the real data; its zero false-positive
  rate on that data is therefore optimistic (reported as a threat to validity).
* Rules run in file order; re-sorting bronze before validation would invalidate
  `cycle_sequence`.
