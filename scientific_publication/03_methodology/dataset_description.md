# Dataset description

**C-MAPSS turbofan engine degradation simulation** (Saxena et al., 2008). Simulated with NASA's Commercial Modular Aero-Propulsion System Simulation. Each trajectory is one engine of a fleet of the same type, starting with unknown initial wear and manufacturing variation, operating normally and then developing a fault. Training trajectories run to failure; test trajectories stop before failure and the true remaining cycles are given in `RUL_FD00x.txt`.

| Subset | Conditions | Fault modes | Train units* | Test units* | Train rows | Test rows |
|---|---|---|---|---|---|---|
| FD001 | 1 (sea level) | HPC degradation | 100 | 100 | 20,631 | 13,096 |
| FD002 | 6 | HPC degradation | 260 | 259 | 53,759 | 33,991 |
| FD003 | 1 (sea level) | HPC + fan degradation | 100 | 100 | 24,720 | 16,596 |
| FD004 | 6 | HPC + fan degradation | 249 | 248 | 61,249 | 41,214 |

\*Counted in the files (E1). The readme states FD004 train 248 / test 249.

**Columns (26).** unit id, cycle, three operational settings, 21 sensor measurements. Sensor symbols and units (Table 2 of Saxena et al., 2008) are listed in `04_technical_documentation/data_dictionary.md`; the mapping of column `k` to row `k` of that table is assumed (not stated in the readme).

**Format.** Space-separated text, two trailing spaces on every line (265,256 of 265,256 lines; E1). No header.

**Nature.** Simulated data. It is not flight, test-cell or spacecraft telemetry, and conclusions about real engines must not be drawn from it.
