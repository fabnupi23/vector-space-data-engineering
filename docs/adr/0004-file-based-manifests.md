# ADR 0004 - File-based manifests

**Context.** Lineage must be auditable offline, survive copying a run directory, and need no service on a laptop.

**Decision.** One `manifest.json` per run (Pydantic model), written atomically, also on failure. The API derives the lineage graph from it.

**Alternatives.** OpenLineage + Marquez, MLflow tracking. Both need a running server; the manifest fields map onto OpenLineage run/dataset facets, so emitting OpenLineage events is a possible extension.

**Consequences.** No cross-run query engine (listing runs scans directories); acceptable at this scale.
