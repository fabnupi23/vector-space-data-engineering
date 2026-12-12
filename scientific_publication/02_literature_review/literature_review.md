# Literature review

Scope: work that bears on (a) the C-MAPSS datasets as research objects, (b) data validation and data quality tooling, (c) provenance and reproducibility, and (d) the analytical engines and formats evaluated. Preference was given to peer-reviewed work and to 2021+ publications where they exist; older foundational work is retained where it defines the object of study. This is a focused review for an engineering contribution, not a systematic review.

## 1. C-MAPSS as a research object

The original archive was generated with the Commercial Modular Aero-Propulsion System Simulation (C-MAPSS) and released for the PHM'08 data challenge (Saxena et al., 2008). The accompanying paper defines how degradation was injected and which 21 of 58 model outputs were released as "sensors". Ramasso and Saxena (2014) reviewed the prognostics literature that used these data, counting more than seventy publications, and warned that many reported comparisons are not valid because studies used different subsets, splits and evaluation choices. That observation is the starting point of this project: if the *preparation* of the data differs silently between studies, model comparisons inherit that variance. Winning entries of the original challenge included a recurrent neural network approach (Heimes, 2008), illustrating that the community focus has been on models.

N-CMAPSS (Arias Chao et al., 2021) extends the setting with full degradation trajectories driven by real recorded flight conditions, distributed as multi-gigabyte HDF5 files under a CC0 1.0 data licence. Its size makes it a natural candidate for out-of-core processing studies; at the time of writing the official download was not available (HTTP 403).

## 2. Data validation and data quality

Schelter et al. (2018) introduced declarative "unit tests for data" executed as aggregation queries on a distributed engine (the basis of Amazon Deequ), with constraint suggestion and anomaly detection on quality metrics over time. Breck et al. (2019) describe the data validation component of Google's TFX platform: schema inference, schema-based validation and training/serving skew detection, deployed at scale. Biessmann et al. (2021) review automated data validation for ML systems and argue that, in practice, its potential is under-used for organisational as well as technical reasons. Ehrlinger and Wöß (2022) surveyed 667 candidate data quality tools, analysed 13 in depth, and found that widely accepted research concepts such as generally applicable quality metrics are rarely implemented in tools. Shome et al. (2022) catalogued "data smells" in 25 public datasets, framing recurring dataset anti-patterns as early indicators of technical debt, in the sense of Sculley et al. (2015).

*Relevance.* These systems target large tabular data and generic constraints (completeness, uniqueness, ranges, distributions). Run-to-failure time series add constraints that are about *order within a trajectory* (cycle sequences, stuck sensors). The cited works evaluate scalability and deployment experience; we did not find in them a controlled evaluation of detection precision/recall against injected faults with known ground truth on a prognostics dataset (see gap analysis).

## 3. Provenance and reproducibility

Herschel et al. (2017) survey provenance along three axes (what it is used for, what form it takes, where it is captured), distinguishing provenance metadata, workflow provenance and data provenance. The FAIR principles (Wilkinson et al., 2016) state that reusability requires rich provenance, and explicitly extend to the workflows that produce data. Gundersen and Kjensmo (2018) found that none of 400 surveyed AI papers documented all variables needed for reproduction. Pimentel et al. (2019) mined about 1.4 million Jupyter notebooks from GitHub and attempted to re-execute them; their journal extension (Pimentel et al., 2021) reports reproduction rates between 4.90% and 15.04% depending on the cell execution order considered, a reminder that ad hoc data preparation in notebooks is fragile.

*Relevance.* The manifest used here is workflow-plus-data provenance at artifact granularity (not cell-level). Its distinguishing design choice is recording both a byte hash and a format-independent logical fingerprint for each artifact, so that "same values, different encoding" can be told apart from "different values".

## 4. Engines and storage

DuckDB (Raasveldt and Mühleisen, 2019) is an embeddable analytical database designed for in-process OLAP. Polars is a multithreaded, vectorised DataFrame engine (software; no archival paper). pandas remains the de-facto default for Python data preparation. Apache Parquet is a columnar file format with per-column encoding and compression. The engines are evaluated here on one concrete workload (group-wise rolling statistics over trajectories) rather than on a general benchmark; results are therefore workload- and machine-specific.

## Reference verification

Every entry in `references.bib` was checked on 2026-12-12 against at least one authoritative record (publisher page, DOI resolver/Crossref, DBLP, official proceedings). Two fields could not be verified and were omitted rather than guessed: the DOI of Pimentel et al. (2019) (its URL and the DOI of its journal extension are given instead) and an archival DOI for Polars (cited as software by URL). Statements attributed to each work above were checked against its abstract or publisher summary; for Heimes (2008) only the bibliographic record and secondary descriptions were accessible, so it is cited only as an example of a challenge entry.
