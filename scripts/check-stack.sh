#!/bin/sh
set -eu
api=$(curl -fsS --max-time 10 http://127.0.0.1:8000/api/health)
echo "$api" | grep -q '"database":"connected"'
page=$(curl -fsS --max-time 30 http://127.0.0.1:3000/)
echo "$page" | grep -q '>Online<'
echo "$page" | grep -q '>Connected<'
echo "Next.js, FastAPI and PostgreSQL are connected."
