# Kotabase production image — multi-stage build (M6).
# Dev image remains .devcontainer/Dockerfile.

FROM python:3.12-slim-bookworm AS builder

WORKDIR /build
COPY pyproject.toml .
COPY core/ core/
COPY app/ app/
RUN pip install --no-cache-dir .

FROM python:3.12-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl ca-certificates gnupg \
    && install -d /usr/share/postgresql-common/pgdg \
    && curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc \
       | gpg --dearmor -o /usr/share/keyrings/postgresql.gpg \
    && echo "deb [signed-by=/usr/share/keyrings/postgresql.gpg] https://apt.postgresql.org/pub/repos/apt bookworm-pgdg main" \
       > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update && apt-get install -y --no-install-recommends \
       postgresql-client-16 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

COPY pyproject.toml .
COPY core/ core/
COPY app/ app/
COPY alembic/ alembic/
COPY alembic.ini .
COPY sql/ sql/
COPY scripts/db-wait.sh scripts/db-ensure-seed.sh scripts/app-entrypoint.sh scripts/
COPY docker/db-init/ docker/db-init/

ENV KOTOBASE_DB_HOST=db \
    KOTOBASE_DB_NAME=kotobase \
    KOTOBASE_DB_USER=postgres \
    KOTOBASE_DB_PASSWORD=postgres \
    PORT=8000

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD curl -f http://localhost:${PORT}/ || exit 1

CMD ["bash", "scripts/app-entrypoint.sh"]
