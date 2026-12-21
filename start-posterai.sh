#!/usr/bin/env bash
set -Eeuo pipefail

root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
cd "$root"
mode="${1:-}"
pg_data="$root/.postgres-local"
python="$root/backend/.venv/bin/python"
backend_pid=""
frontend_pid=""
started_db=false

fail() { printf 'PosterAI: %s\n' "$*" >&2; exit 1; }
cleanup() {
    if [[ -n "$frontend_pid" ]]; then kill -TERM -- "-$frontend_pid" 2>/dev/null || true; fi
    if [[ -n "$backend_pid" ]]; then kill -TERM -- "-$backend_pid" 2>/dev/null || true; fi
    if [[ -n "$frontend_pid" ]]; then wait "$frontend_pid" 2>/dev/null || true; fi
    if [[ -n "$backend_pid" ]]; then wait "$backend_pid" 2>/dev/null || true; fi
    if "$started_db"; then "$pg_ctl" -D "$pg_data" -m fast -w stop; fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

[[ "$mode" == "" || "$mode" == "--check" ]] || fail "Usage: $0 [--check]"
[[ -f .env && -x "$python" ]] || fail "Complete the native setup in README.md first."
[[ -x frontend/node_modules/.bin/next ]] || fail "Install the frontend dependencies with npm ci from frontend."
if ! command -v node >/dev/null; then
    for candidate in "${NVM_DIR:-$HOME/.nvm}"/versions/node/*/bin; do
        if [[ -x "$candidate/node" ]]; then export PATH="$candidate:$PATH"; fi
    done
fi
command -v node >/dev/null || fail "Install Node.js before launching PosterAI."

exec 9>.posterai-launch.lock
flock -n 9 || fail "PosterAI is already starting or running in another launcher window."

open_browser() {
    if command -v xdg-open >/dev/null; then
        xdg-open http://localhost:3000 >/dev/null 2>&1 9>&- &
    fi
}

web_ports_occupied=false
if [[ "$mode" == --check ]]; then
    # Use isolated web ports so the check cannot mistake an existing stack for this one.
    read -r backend_port frontend_port < <("$python" - <<'PYCODE'
import socket

with socket.socket() as api, socket.socket() as web:
    api.bind(("127.0.0.1", 0))
    web.bind(("127.0.0.1", 0))
    print(api.getsockname()[1], web.getsockname()[1])
PYCODE
)
else
    backend_port=8000
    frontend_port=3000
    if ! "$python" - <<'PYCODE'
import socket

try:
    with socket.socket() as api, socket.socket() as web:
        for listener, port in ((api, 8000), (web, 3000)):
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind(("127.0.0.1", port))
except OSError:
    raise SystemExit(1) from None
PYCODE
    then
        web_ports_occupied=true
    fi
fi

# Use the same settings loader as FastAPI. Keep the database URL and secrets in Python.
db_info="$(cd backend && "$python" - <<'PY'
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from app.core.config import Settings
from app.core.database import build_engine

settings = Settings()
url = settings.sqlalchemy_url
try:
    with build_engine(settings).connect() as connection:
        connection.execute(text("SELECT 1"))
    print("ready", 0)
except SQLAlchemyError:
    if url.host not in {"127.0.0.1", "localhost"}:
        print("external", 0)
    else:
        print("local", url.port or 5432)
PY
)"
read -r db_status db_port <<< "$db_info"

if [[ "$db_status" != ready ]]; then
    [[ "$db_status" == local ]] || fail "The configured PostgreSQL host is unreachable."
    [[ -f "$pg_data/PG_VERSION" ]] || fail "No saved local database found. See README.md for database setup."
    pg_major="$(<"$pg_data/PG_VERSION")"
    pg_ctl="$root/.postgres-tools/node_modules/@embedded-postgres/linux-x64/native/bin/pg_ctl"
    if [[ ! -x "$pg_ctl" ]]; then
        pg_ctl="$(command -v pg_ctl || true)"
        if [[ -x "/usr/lib/postgresql/$pg_major/bin/pg_ctl" ]]; then
            pg_ctl="/usr/lib/postgresql/$pg_major/bin/pg_ctl"
        fi
    fi
    [[ -n "$pg_ctl" ]] || fail "PostgreSQL $pg_major tools are missing. See README.md."
    [[ "$("$pg_ctl" --version)" =~ [[:space:]]${pg_major}\. ]] || fail "The PostgreSQL tools must match the saved database version ($pg_major)."
    if "$pg_ctl" -D "$pg_data" status >/dev/null 2>&1; then
        fail "The saved database is running but its configured connection failed. Check .env."
    fi
    printf 'Starting PostgreSQL on port %s…\n' "$db_port"
    "$pg_ctl" -D "$pg_data" -l "$pg_data/pa.log" -o "-h 127.0.0.1 -p $db_port -k /tmp" -w start 9>&-
    started_db=true
fi

printf 'Checking the database schema…\n'
(cd backend && "$python" -m alembic upgrade head)
if "$web_ports_occupied"; then
    if ./scripts/check-stack.sh >/dev/null 2>&1; then
        # Independently started web services still need this database after we exit.
        started_db=false
        printf 'PosterAI is already running at http://localhost:3000\n'
        open_browser
        exit 0
    fi
    fail "Port 3000 or 8000 is occupied and the existing PosterAI stack is unhealthy."
fi

printf 'Starting FastAPI and Next.js…\n'
(cd backend && exec setsid "$python" -m uvicorn app.main:app --host 127.0.0.1 --port "$backend_port" --no-access-log --no-proxy-headers) 9>&- &
backend_pid=$!
(cd frontend && export NEXT_TELEMETRY_DISABLED=1 API_BASE_URL="http://localhost:$backend_port" NEXT_PUBLIC_API_URL="http://localhost:$backend_port" &&
    exec setsid node node_modules/next/dist/bin/next dev --webpack --hostname 127.0.0.1 --port "$frontend_port") 9>&- &
frontend_pid=$!

ready=false
for ((attempt=0; attempt<60; attempt++)); do
    kill -0 "$backend_pid" "$frontend_pid" 2>/dev/null || fail "A service exited during startup. See the log above."
    if curl -fsS --max-time 2 "http://localhost:$backend_port/api/health" 2>/dev/null | grep -q '"database":"connected"' &&
       page="$(curl -fsS --max-time 8 "http://localhost:$frontend_port/" 2>/dev/null)" &&
       [[ "$page" == *">Online<"* && "$page" == *">Connected<"* ]]; then
        ready=true
        break
    fi
    sleep 1
done
"$ready" || fail "The application did not become ready. See the log above."
printf '\nNext.js, FastAPI and PostgreSQL are connected.\n'
if [[ "$mode" == --check ]]; then exit 0; fi
printf 'PosterAI is ready at http://localhost:3000. Leave this window open and press Ctrl+C to stop.\n'
open_browser
wait -n "$backend_pid" "$frontend_pid"
fail "A service stopped."
