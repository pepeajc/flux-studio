#!/usr/bin/env bash
# Arranca backend y frontend juntos; Ctrl+C para ambos.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

cleanup() {
  trap - INT TERM EXIT
  kill 0 2>/dev/null || true
}
trap cleanup INT TERM EXIT

(cd "$ROOT/backend" && uv run python -m app) &
(cd "$ROOT/frontend" && npm run dev) &

wait
