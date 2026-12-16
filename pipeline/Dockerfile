# Image for the whole pipeline (Dagster + dbt + DuckDB).
# Data and database are NOT copied in, they come in as volumes (see docker-compose.yaml).
# Run from the repo root: docker compose up --build pipeline  → localhost:3000

FROM python:3.13-slim
WORKDIR /app

RUN pip install uv

# dependencies first, so Docker can cache this slow step
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project

# then our own code (src/, dbt/, ...) and install the package
COPY . .
RUN uv sync --locked

# so dagster can find dbt
ENV PATH="/app/.venv/bin:$PATH"

# quiet terminal: no telemetry text, no python warnings
ENV DAGSTER_HOME=/app/dagster_home
ENV PYTHONWARNINGS=ignore
RUN mkdir -p $DAGSTER_HOME && printf "telemetry:\n  enabled: false\n" > $DAGSTER_HOME/dagster.yaml

EXPOSE 3000
# print the link for the browser, then start dagster
# --log-level warning hides dagster's own "0.0.0.0" line (errors still show)
CMD ["sh", "-c", "echo 'Open http://localhost:3000 in your browser' && exec dagster dev -h 0.0.0.0 -p 3000 --log-level warning"]