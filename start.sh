#!/usr/bin/env bash
# Start Claude Code in this folder with .env loaded, so .mcp.json can expand ${VARS}.
set -euo pipefail
cd "$(dirname "$0")"
[ -f .env ] || { echo "No .env here. Copy .env.example to .env and fill it in." >&2; exit 1; }
set -a; . ./.env; set +a
exec claude "$@"
