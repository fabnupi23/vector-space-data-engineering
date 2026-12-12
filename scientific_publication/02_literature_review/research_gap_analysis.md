# Research gap analysis

**Status: preliminary.** The review is focused, not systematic. A claim of novelty would require a systematic search (e.g. Scopus/IEEE Xplore/ACM DL queries with documented strings and screening), which has not been done. The paper therefore claims *engineering contributions with empirical evaluation*, not novelty.

## Observed gap (to be confirmed by a systematic search)

1. Data validation systems are evaluated on scalability and deployment experience (Schelter et al., 2018; Breck et al., 2019), not, in the works reviewed, on detection precision/recall against controlled faults with known ground truth.
2. Prognostics studies on C-MAPSS document models in detail but rarely the data-preparation path; Ramasso and Saxena (2014) show the consequences for comparability.
3. Reproducibility studies (Gundersen and Kjensmo, 2018; Pimentel et al., 2019) diagnose the problem; few dataset-specific pipelines report a measured reproducibility check that separates byte identity from logical identity.

## What would falsify the gap

Finding prior work that (a) evaluates time-series-specific validation rules by fault injection with ground truth on C-MAPSS or similar prognostics data, or (b) publishes a provenance-tracked reference pipeline for C-MAPSS with measured reproducibility. If found, the contribution would be repositioned as a replication/extension.

## Next action

Run a documented systematic search (planned queries: `"data validation" AND ("fault injection" OR "error injection")`, `"C-MAPSS" AND ("preprocessing" OR "data quality" OR "pipeline")`, `"data provenance" AND "reproducibility" AND "time series"`) on Scopus, IEEE Xplore and ACM DL, and record screening decisions in this folder.
