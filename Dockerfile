# syntax=docker/dockerfile:1.7
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

FROM base AS build
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --upgrade pip setuptools && pip wheel --wheel-dir /wheels ".[api,dashboard]"

FROM base AS runtime
RUN useradd --create-home --uid 10001 vsde
COPY --from=build /wheels /wheels
RUN pip install /wheels/*.whl && rm -rf /wheels
COPY configs ./configs
COPY src/vsde/dashboard/app.py ./dashboard_app.py
RUN mkdir -p /app/runs /app/data /app/experiments/results && chown -R vsde:vsde /app
USER vsde
ENV VSDE_RUNS_DIR=/app/runs VSDE_DATA_DIR=/app/data VSDE_RESULTS_DIR=/app/experiments/results
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["vsde", "serve", "--host", "0.0.0.0", "--port", "8000"]
