# ADR 0003 - Byte hash and logical fingerprint

**Context.** Reproducibility can fail because values change or because only the encoding changes (library upgrade, compression settings). A single file hash cannot tell these apart.

**Decision.** Record `sha256` (bytes) and `fingerprint` (column names, logical types, IEEE-754 little-endian / UTF-8 values in row order, normalised -0.0 and NaN) for every artifact.

**Consequences.** E5 can state *which* kind of identity holds within and across platforms. Fingerprinting costs a full pass over each table; E6 measures that overhead.
