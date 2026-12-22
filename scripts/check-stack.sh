#!/bin/sh
set -eu
api=$(curl -fsS --max-time 10 http://127.0.0.1:8000/api/health)
echo "$api" | grep -q '"status":"ok"'
page=$(curl -fsS --max-time 30 http://127.0.0.1:3000/)
echo "$page" | grep -q 'What poster should we create?'
echo "Next.js and FastAPI are connected."
