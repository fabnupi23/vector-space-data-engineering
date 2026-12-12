# ADR 0007 - Dataset selection

**Context.** The original C-MAPSS catalogue entry was unavailable on 2026-12-11; another official entry serves `CMAPSSData.zip`. N-CMAPSS (Arias Chao et al., 2021) is better suited to scalability work (multi-GB HDF5) but its official download returned HTTP 403 (also via the PHM Society mirror page, which links the same object).

**Decision.** Use the official C-MAPSS archive (pinned by SHA-256). Implement and test the N-CMAPSS converter on synthetic HDF5 files and keep experiment E8 as NOT YET EXECUTED. Do not use unofficial re-uploads (e.g. community mirrors), whose provenance cannot be verified.

**Consequences.** Scalability is studied with deterministic synthetic scale-up of the real table (E3, E4) and with a synthetic N-CMAPSS-shaped file (E7), both clearly labelled.
