# Publication formats

The files in this folder are built from the Markdown manuscripts in [../06_scientific_paper/](../06_scientific_paper/). Edit the Markdown, never the built files.

| File | Content | Status |
|---|---|---|
| `paper.pdf` | English manuscript, A4, via pandoc and Typst | DRAFT: pending owner review |
| `paper_es.pdf` | Spanish version, A4 | DRAFT: pending owner review |
| `paper.docx` | English manuscript as Word, for comments and track changes | DRAFT |
| `paper.tex` | English manuscript as standalone LaTeX, as a starting point for a venue template | DRAFT |

## Rebuilding

The build needs pandoc 3.1 or later and Typst 0.11 or later. It was last built with pandoc 3.14 and Typst 0.15.1.

```sh
python ../../scripts/summarize_results.py   # refresh the result tables in the manuscripts
sh build.sh
```

`typst_layout.yaml` holds the page settings: A4, 10 pt, 2 cm margins.

## Checks made on the current build

- **Text extraction.** Text was extracted from both PDFs with `pdftotext -enc UTF-8`. Accented names (Núñez, Wöß, Mühleisen), the degree sign and the em dash came through intact, with no replacement characters.
- **Visual review.** The pages with the widest tables (E3, E4) and the references were rendered and inspected.

## Not included

- **Venue templates.** `paper.tex` is generic pandoc LaTeX, not a journal or conference template. No venue has been chosen; see [../10_publication_strategy/submission_guide.md](../10_publication_strategy/submission_guide.md).
- **Supplementary material.** There is no separate supplementary package. The supplementary data is the full set of result directories under `experiments/results/`, together with the generated tables and figures in [../05_experimental_results/](../05_experimental_results/), all of which are in the repository.
