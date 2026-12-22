#!/usr/bin/env bash
set -Eeuo pipefail

root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
cd "$root"
mode="${1:-}"
python="$root/backend/.venv/bin/python"
backend_pid=""
frontend_pid=""

fail() { printf 'PosterAI: %s\n' "$*" >&2; exit 1; }
cleanup() {
    if [[ -n "$frontend_pid" ]]; then kill -TERM -- "-$frontend_pid" 2>/dev/null || true; fi
    if [[ -n "$backend_pid" ]]; then kill -TERM -- "-$backend_pid" 2>/dev/null || true; fi
    if [[ -n "$frontend_pid" ]]; then wait "$frontend_pid" 2>/dev/null || true; fi
    if [[ -n "$backend_pid" ]]; then wait "$backend_pid" 2>/dev/null || true; fi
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

if "$web_ports_occupied"; then
    if ./scripts/check-stack.sh >/dev/null 2>&1; then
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
    if curl -fsS --max-time 2 "http://localhost:$backend_port/api/health" 2>/dev/null | grep -q '"status":"ok"' &&
       page="$(curl -fsS --max-time 8 "http://localhost:$frontend_port/" 2>/dev/null)" &&
       [[ "$page" == *"What poster should we create?"* ]]; then
        ready=true
        break
    fi
    sleep 1
done
"$ready" || fail "The application did not become ready. See the log above."
printf '\nNext.js and FastAPI are connected.\n'
if [[ "$mode" == --check ]]; then exit 0; fi
printf 'PosterAI is ready at http://localhost:3000. Leave this window open and press Ctrl+C to stop.\n'
open_browser
wait -n "$backend_pid" "$frontend_pid"
fail "A service stopped."
