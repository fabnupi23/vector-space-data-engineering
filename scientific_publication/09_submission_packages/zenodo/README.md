# Zenodo package (prepared, not uploaded)

Recommended path: enable the GitHub-Zenodo integration for the repository (owner's Zenodo account), then publish GitHub release `v0.1.0`; Zenodo archives the tag and mints a DOI. Metadata: `.zenodo.json` at the repository root (derived from `08_repository_metadata/zenodo_metadata.json`).

Do **not** upload the C-MAPSS archive or any `runs/` output. The release contains code, configs, docs and aggregate results only.

Release checklist: CI green on the tagged commit - CHANGELOG entry - CITATION.cff version/date - author metadata confirmed by the owner - licence MIT - description states independence from NASA.
