# Research proposal

**Working title.** A Reproducible Data Engineering Pipeline for Aerospace Telemetry: Data Quality, Traceability, and Time-Series Processing.

**Precise scope of the title.** "Aerospace telemetry" here means *aerospace-related simulated sensor time series*: the NASA C-MAPSS turbofan degradation archive. No operational spacecraft or engine telemetry is used.

## Problem

Public prognostics datasets such as C-MAPSS have been used in a large body of work (Ramasso and Saxena, 2014, counted more than seventy publications by 2014). Most of that work concentrates on the predictive model; the data preparation that precedes it is typically an undocumented script or notebook. Two consequences motivate this project:

1. **Silent data defects.** Generic cleaning (drop nulls, drop duplicates) does not detect domain defects such as reordered cycles, unit conversions or stuck sensors, and nothing records what was removed or why.
2. **Weak provenance.** Without hashes of inputs, configuration and code, a reported result cannot be tied to the exact data that produced it, and a re-run cannot be shown to be identical (Gundersen and Kjensmo, 2018; Pimentel et al., 2019).

## Approach

Build and evaluate a layered pipeline (bronze, quarantine, silver, gold) with (i) a declarative, row-level data contract, (ii) a run manifest that records byte hashes and logical fingerprints of every artifact plus configuration, code and environment, and (iii) deterministic transformations fitted on the training split only. Evaluate it with eight pre-registered experiments (E1-E8) whose protocols are fixed in `03_methodology/experimental_protocol.md` before execution.

## Why it matters

Prognostics results are only as trustworthy as the data path that produced them. A pipeline whose quality checks are measurable (precision/recall on injected faults) and whose outputs are verifiably reproducible gives downstream modelling work, including later projects of VECTOR SPACE AI LAB (anomaly detection on the gold tables), a defensible foundation.
