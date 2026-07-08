#!/usr/bin/env bash
# Install PostgreSQL 16 client tools (pg_dump/pg_restore) on Debian bookworm.
# Bookworm's default postgresql-client is v15; seed restore needs v16+.
set -euo pipefail

if pg_restore --version 2>/dev/null | grep -qE 'pg_restore \(PostgreSQL\) 1[6-9]'; then
  echo "postgresql-client-16 already available: $(pg_restore --version)"
  exit 0
fi

export DEBIAN_FRONTEND=noninteractive
. /etc/os-release
codename="${VERSION_CODENAME:-bookworm}"

apt-get update -qq
apt-get install -y -qq curl ca-certificates gnupg
install -d /usr/share/postgresql-common/pgdg
curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc \
  | gpg --dearmor -o /usr/share/keyrings/postgresql.gpg
echo "deb [signed-by=/usr/share/keyrings/postgresql.gpg] https://apt.postgresql.org/pub/repos/apt ${codename}-pgdg main" \
  > /etc/apt/sources.list.d/pgdg.list
apt-get update -qq
apt-get install -y -qq postgresql-client-16
echo "Installed $(pg_restore --version)"
