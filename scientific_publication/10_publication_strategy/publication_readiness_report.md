# Publication readiness report

**Date:** 2026-12-13. **Version:** 0.1.0.

**Overall status: DRAFT — technically complete, pending owner review.** The software, the experiments and the manuscript are complete for version 0.1.0. Nothing has been submitted, deposited or announced, and nothing will be until the owner approves it.

Status values used in this report:

| Status | Meaning |
|---|---|
| COMPLETED | Done and verified; ready to use as is. |
| DRAFT | Complete content, but not yet reviewed and approved by the owner. |
| PENDING EXPERIMENTS | Depends on an experiment that has not run. |
| PENDING OWNER REVIEW | Needs a decision or approval only the owner can give. |
| NOT APPLICABLE | Does not apply to this project; the reason is given. |

## Assets

| Folder / asset | Status | Notes |
|---|---|---|
| 01 research proposal | COMPLETED | Questions RQ1–RQ7 match the experiments. |
| 02 literature review and `references.bib` | COMPLETED | 19 references, verified 2026-12-11/12 (title, authors, year, venue, DOI or URL). Where no DOI could be verified, none is given. The search was focused, not systematic, and the paper makes no novelty claim. |
| 03 methodology | COMPLETED | |
| 04 technical documentation | COMPLETED | |
| 05 experimental results: E1–E7 | COMPLETED | Generated from executions on commit `8e0daa9`, clean tree. The timing experiments ran on AC power. Conditions are stated under every table. |
| 05 experimental results: E8 | **PENDING EXPERIMENTS** | N-CMAPSS official download returned HTTP 403 (2026-12-11). Reported as NOT YET EXECUTED. |
| 06 manuscript EN (`scientific_paper_en.md`) | DRAFT | All 20 required sections are present, with no placeholders. Numbers come from the generated tables. |
| 06 Spanish version (`scientific_paper_es.md`) | DRAFT | Full translation, with the same tables and references. |
| 06 abstracts, keywords | DRAFT | The abstracts are copied from the manuscripts. |
| 06 acknowledgments | **PENDING OWNER REVIEW** | Includes the AI-assistance disclosure and the statements on no funding and no competing interests. The owner must confirm these statements are accurate. |
| 07 PDF / DOCX / TeX | DRAFT | Built with pandoc 3.14 and Typst 0.15.1. PDF text extracts correctly, including accented names. Pages with wide tables were inspected visually. |
| 08 `CITATION.cff`, Zenodo metadata | DRAFT | Author name confirmed by the owner (2026-12-12). No ORCID and no DOI. |
| 08 ORCID metadata | **PENDING OWNER REVIEW** | The owner has no ORCID iD registered for this work. Registering one is the owner's action. |
| 09 preprint package | DRAFT | Instructions only. **Nothing has been submitted.** |
| 09 announcement drafts (LinkedIn EN/ES) | DRAFT | **Never posted.** Posting is the owner's action. |
| 09 Zenodo package | **PENDING OWNER REVIEW** | Creating a Zenodo record needs explicit owner approval. |
| 09 conferences / journals | **PENDING OWNER REVIEW** | No venue chosen, nothing submitted, no fees accepted. |
| 09 Google Scholar | NOT APPLICABLE (for now) | Google Scholar indexes items once they are hosted somewhere indexable (for example a Zenodo record or an arXiv preprint). Nothing is to be done until one exists. |
| 10 publication strategy | COMPLETED | Checklist, submission guide, distribution strategy and this report. |

## Integrity checks

| Check | Result |
|---|---|
| Every reported number traces to a result directory | Yes. Every table carries its source path, and `scripts/summarize_results.py` writes all of them. |
| Executions not used are kept and explained | Yes, in [experiments/results/README.md](../../experiments/results/README.md). |
| Unexecuted experiments labelled | E8: NOT YET EXECUTED |
| C-MAPSS described as simulated data | Yes, in the abstract, Section 6, Section 12 and the conclusions. |
| No claim of NASA (or other) affiliation, endorsement or sponsorship | Yes. The disclaimer is on the first page and in the acknowledgments. |
| No claim of peer review or acceptance | Yes. The first page states "not peer reviewed" and "not submitted". |
| C-MAPSS archive not redistributed | Yes. `data/` is excluded from git, and the software downloads the archive and verifies its SHA-256. |

## What remains, and who does it

**Owner actions:**

1. Read and approve the manuscript (EN, and ES if it will be published), including the acknowledgments and the AI-assistance disclosure.
2. Decide the licence of the manuscript. CC BY 4.0 is proposed; the code is MIT.
3. Optionally, register an ORCID iD and add it to `CITATION.cff` and the Zenodo metadata.
4. Approve, or not, a Zenodo deposit (to obtain a DOI) and/or a preprint submission. See [submission_guide.md](submission_guide.md).
5. Approve, or not, the announcement drafts.

**Technical work for a later version:**

1. Run E8 when the official N-CMAPSS distribution is reachable.
2. Repeat the timing experiments on a second machine and on Linux.
3. Carry out a systematic literature search, if a novelty claim is ever to be made.
