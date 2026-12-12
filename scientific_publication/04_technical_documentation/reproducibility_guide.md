# Reproduction guide

```bash
git clone https://github.com/fabnupi23/vector-space-data-engineering
cd vector-space-data-engineering
python -m venv .venv && . .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[api,dashboard,postgres,figures,dev]"

vsde download cmapss          # official URL, verified size + SHA-256
vsde run                      # full pipeline -> runs/<run_id>/
vsde experiment E1            # ... E2, E3, E4, E5, E6, E7 (E8 reports NOT YET EXECUTED)
pytest                        # 100+ tests; real-data tests run when the archive is present
```

E4's PostgreSQL arm needs a throwaway local database and `VSDE_POSTGRES_DSN`; without it the experiment runs the file formats and records PostgreSQL as skipped. Expected duration on the reference workstation: E1 < 1 min, E2 about 1-2 min, E3/E4 tens of minutes, E5/E6 a few minutes, E7 a few minutes plus synthetic file generation.

Timings will differ on other hardware; compare *relative* results and use the `experiment.json` environment record of the published runs as the reference context.
