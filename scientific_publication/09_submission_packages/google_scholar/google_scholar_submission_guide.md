# Google Scholar discoverability guide

Google Scholar has no upload form for papers; it crawls scholarly sites. Uploading a PDF anywhere does **not** guarantee indexing.

What increases the chance of correct indexing (per Google Scholar's inclusion guidelines - re-read https://scholar.google.com/intl/en/scholar/inclusion.html before acting):

1. Host the paper on a recognised scholarly server (arXiv, Zenodo, OSF Preprints, an institutional repository). These are crawled routinely.
2. One stable URL per paper, serving a **text-based PDF** (not scanned) whose first page shows the title (largest font), the authors below it, and a references section.
3. Keep title and author names identical across the PDF, the hosting page metadata, the repository and CITATION.cff.
4. If self-hosting (e.g. GitHub Pages), use HTML meta tags (`citation_title`, `citation_author`, `citation_publication_date`, `citation_pdf_url`) on the abstract page; do not put several papers on one page.
5. After the paper appears, the owner can add it to a Google Scholar profile (created by the owner).

The generated `07_publication_formats/paper.pdf` is produced from text with embedded fonts so that its text is extractable (checked when built).
