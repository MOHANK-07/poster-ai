#!/usr/bin/env bash
set -euo pipefail

# Render supplies the HTTPS origin for the secure cookie and CSRF checks.
export FRONTEND_URL="${FRONTEND_URL:-${RENDER_EXTERNAL_URL:?Set FRONTEND_URL to the public HTTPS origin}}"

(
    cd backend
    alembic upgrade head
)

(cd backend && exec uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers) &
api_pid=$!
(cd frontend && exec node node_modules/next/dist/bin/next start --hostname 0.0.0.0 --port "${PORT:-10000}") &
web_pid=$!

cleanup() {
    kill "$api_pid" "$web_pid" 2>/dev/null || true
    wait "$api_pid" "$web_pid" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 0' TERM INT
wait -n "$api_pid" "$web_pid"
