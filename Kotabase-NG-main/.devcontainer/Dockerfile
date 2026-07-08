# Dev image — extend as milestones add system deps (SudachiPy, etc.)
FROM python:3.12-bookworm

# Match docker-compose postgres:16 — bookworm default client is v15.
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ca-certificates \
    gnupg \
    && install -d /usr/share/postgresql-common/pgdg \
    && curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc \
       | gpg --dearmor -o /usr/share/keyrings/postgresql.gpg \
    && echo "deb [signed-by=/usr/share/keyrings/postgresql.gpg] https://apt.postgresql.org/pub/repos/apt bookworm-pgdg main" \
       > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update && apt-get install -y --no-install-recommends \
    postgresql-client-16 \
    git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace

# Default env matches docker-compose `db` service (overridable via .env)
ENV KOTOBASE_DB_HOST=db \
    KOTOBASE_DB_NAME=kotobase \
    KOTOBASE_DB_USER=postgres \
    KOTOBASE_DB_PASSWORD=postgres
