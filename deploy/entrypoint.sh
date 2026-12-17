#!/usr/bin/env bash
# ==============================================================================
# VeriScholar API Container Entrypoint
# Waits for PostgreSQL, initializes schema, optionally seeds demo data, and
# hands off cleanly to the main ASGI process (uvicorn).
# ==============================================================================
set -euo pipefail

echo "[verischolar-api] Waiting for PostgreSQL connectivity..."
uv run --no-dev python - <<'PY'
import os
import socket
import sys
import time
from urllib.parse import urlparse

raw_url = os.environ.get("DATABASE_URL", "")
if not raw_url:
    sys.exit(0)

# Normalize SQLAlchemy asyncpg URL for urlparse
normalized = raw_url.replace("postgresql+asyncpg://", "postgresql://")
parsed = urlparse(normalized)
host = parsed.hostname or "postgres"
port = parsed.port or 5432

max_retries = int(os.environ.get("DB_WAIT_RETRIES", "30"))
interval = float(os.environ.get("DB_WAIT_INTERVAL", "2"))

for attempt in range(1, max_retries + 1):
    try:
        with socket.create_connection((host, port), timeout=3):
            print(f"[verischolar-api] PostgreSQL reachable at {host}:{port}")
            sys.exit(0)
    except OSError as exc:
        if attempt == max_retries:
            print(f"[verischolar-api] ERROR: PostgreSQL unreachable at {host}:{port}: {exc}", file=sys.stderr)
            sys.exit(1)
        print(f"[verischolar-api] Waiting for {host}:{port} ({attempt}/{max_retries})...")
        time.sleep(interval)
PY

if [ "${SKIP_DB_INIT:-false}" != "true" ]; then
    echo "[verischolar-api] Initializing database schema..."
    uv run --no-dev python -m api.db.init_db
fi

if [ "${AUTO_SEED_DEV_DATA:-false}" = "true" ]; then
    echo "[verischolar-api] Seeding landmark papers & Knowledge Graph if database is empty..."
    uv run --no-dev python scripts/dev/seed.py --if-empty --with-landmark || \
        echo "[verischolar-api] Warning: auto-seed skipped or encountered a non-fatal error."
fi

echo "[verischolar-api] Starting server: $*"
exec "$@"
