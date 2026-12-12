# Reproducibility protocol

1. **Environment.** Python 3.12; dependencies from `pyproject.toml` (exact versions used are recorded in every `experiment.json` and run manifest).
2. **Data.** `vsde download cmapss` fetches the archive from its official URL and refuses it unless size and SHA-256 match.
3. **Configuration.** All parameters live in `configs/`; the canonical-JSON SHA-256 of the pipeline configuration is stored in every manifest.
4. **Code version.** Manifests and experiment records store the git commit and a dirty flag.
5. **Randomness.** Fault injection, scale-up noise and synthetic files use explicit seeds (numpy `default_rng`).
6. **Execution.** `vsde run` for the pipeline; `vsde experiment E1` ... `E7` for experiments.
7. **Verification.** `python scripts/compare_fingerprints.py RUN_A RUN_B --require-identical` compares two runs; CI does it on every push on Linux and reports the comparison with the committed Windows fingerprints.
8. **Expectation.** Logical identity is expected across platforms for integer/string columns and for floating-point columns whose computation is order-deterministic; any cross-platform difference is reported, not hidden (E5).
