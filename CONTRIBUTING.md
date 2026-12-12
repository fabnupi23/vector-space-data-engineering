# Contributing

1. Open an issue describing the change.
2. Set up: `python -m venv .venv`, activate it, `pip install -e ".[api,dashboard,postgres,figures,dev]"`.
3. Before pushing: `ruff check src tests scripts && ruff format --check src tests scripts && mypy && pytest`.
4. Data rules: never commit `data/`, `runs/` or anything derived row-by-row from the C-MAPSS archive. Tests use the synthetic archive (`vsde.synthetic`).
5. Experiment results are only added by running `vsde experiment <EID>`; never edit files under `experiments/results/` by hand.
6. Significant design changes need an ADR in `docs/adr/`.
