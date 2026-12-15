#!/usr/bin/env sh
# Development mode: the local server, and the interface reloaded at each change.
# Usage: ./scripts/start-dev.sh [options of « vigie app », for example --demo]
set -eu
cd "$(dirname "$0")/.."

[ -d frontend/node_modules ] || (cd frontend && npm ci)

uv run vigie app --no-browser --dev-origin http://127.0.0.1:5174 "$@" &
server=$!
trap 'kill -INT "$server" 2>/dev/null || true; wait "$server" 2>/dev/null || true' EXIT INT TERM

echo "Ouvrez l'adresse affichée par Vigie : elle mène à l'interface de développement."
cd frontend
npm run dev
