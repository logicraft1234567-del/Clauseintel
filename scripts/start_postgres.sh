#!/usr/bin/env bash
# Local PostgreSQL 16 in Docker for development (same engine as production). Data persists in .pgdata/.
set -euo pipefail
docker rm -f clauseintel-pg >/dev/null 2>&1 || true
docker run -d --name clauseintel-pg -p 127.0.0.1:5432:5432 \
  -e POSTGRES_USER=clauseintel -e POSTGRES_PASSWORD=clauseintel -e POSTGRES_DB=clauseintel \
  -v "$PWD/.pgdata:/var/lib/postgresql/data" postgres:16
for i in $(seq 1 30); do docker exec clauseintel-pg pg_isready -U clauseintel >/dev/null 2>&1 && { echo "PostgreSQL READY"; echo "Add to .env:  DATABASE_URL=postgresql://clauseintel:clauseintel@127.0.0.1:5432/clauseintel"; exit 0; }; sleep 1; done
echo "PostgreSQL did not become ready; check: docker logs clauseintel-pg" >&2; exit 1
