# Submission guide

**Nothing has been submitted.** Every action below requires the owner's explicit approval. Requirements, fees and policies change; each row says what to verify on the official page *at submission time*. Items marked "verify" were not confirmed for this document.

| Destination | Fit | Format | Notes to verify before acting |
|---|---|---|---|
| Zenodo (https://zenodo.org) | software + technical report DOI | GitHub release integration, PDF | free for researchers; per-record size limits; choose licence (code MIT, text CC BY 4.0); DOI minted on publish (versioned + concept DOI) |
| arXiv (https://arxiv.org), category cs.DB (cross-list cs.SE) | preprint of the paper | LaTeX source preferred, or PDF | first-time submitters in a category may need an endorsement (verify current policy); moderation, not peer review; licence choice is irrevocable |
| OSF Preprints (https://osf.io/preprints) | alternative preprint server | PDF | free; moderation by the server (verify) |
| Journal of Open Source Software (https://joss.theoj.org) | short software paper | Markdown paper.md + repository | verify scope/eligibility criteria (substantial scholarly effort, history of development, documentation, tests); open peer review on GitHub |
| PHM Society Annual Conference (https://phmsociety.org) | prognostics community; C-MAPSS is its benchmark | conference template | verify call for papers, deadlines, registration fees, copyright form |
| ACM SIGMOD DEEM workshop (Data Management for End-to-End ML) | data validation for ML pipelines | ACM template | verify call, dates, fees |
| MDPI *Data* / similar data-centred journals | data descriptor / pipeline paper | journal template | verify article processing charges before any submission (paid; owner approval required) |

## Recommended sequence
1. Owner reviews the manuscript and confirms authorship metadata.
2. Tag `v0.1.0` on GitHub and, with approval, archive it on Zenodo (software DOI).
3. Post the technical report as a preprint (arXiv cs.DB or OSF) with the software DOI in the data/code availability statement.
4. Decide between a software venue (JOSS) and a community venue (PHM Society / DEEM) after the systematic literature search (`02_literature_review/research_gap_analysis.md`).
