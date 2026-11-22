#!/usr/bin/env bash
# Run the local API and the Web UI dev server together.
#
#   bash scripts/dev.sh              # API on 127.0.0.1:8765 + Vite on 5173
#   bash scripts/dev.sh --api-only   # API only (e.g. to test the CLI/API by curl)
#   bash scripts/dev.sh --web-only   # Vite only, against an API you started yourself
#
# The API port is fixed at 8765 because apps/web/vite.config.ts proxies /api to
# it; changing one without the other produces a UI that silently 404s.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

API_PORT=8765
API_ONLY=0
WEB_ONLY=0
DATA_DIR=""
while [ "$#" -gt 0 ]; do
    case "$1" in
        --api-only)
            API_ONLY=1
            shift
            ;;
        --web-only)
            WEB_ONLY=1
            shift
            ;;
        --data-dir)
            DATA_DIR="${2:?--data-dir needs a path}"
            shift 2
            ;;
        *)
            echo "unknown argument: $1" >&2
            exit 2
            ;;
    esac
done

VENV_PY="$REPO_ROOT/.venv/bin/python"
if [ "$WEB_ONLY" -eq 0 ] && [ ! -x "$VENV_PY" ]; then
    echo "error: missing .venv. Run bash scripts/bootstrap.sh first." >&2
    exit 1
fi
if [ "$API_ONLY" -eq 0 ] && [ ! -d "$REPO_ROOT/node_modules" ]; then
    echo "error: missing node_modules. Run npm ci first." >&2
    exit 1
fi

API_PID=""
cleanup() {
    if [ -n "$API_PID" ] && kill -0 "$API_PID" 2>/dev/null; then
        echo
        echo "stopping API (pid $API_PID)"
        kill "$API_PID" 2>/dev/null || true
        wait "$API_PID" 2>/dev/null || true
    fi
}
trap cleanup EXIT INT TERM

if [ "$WEB_ONLY" -eq 0 ]; then
    API_ARGS=(serve --port "$API_PORT" --no-ui)
    if [ -n "$DATA_DIR" ]; then
        API_ARGS=(--data-dir "$DATA_DIR" "${API_ARGS[@]}")
    fi
    echo "==> api  http://127.0.0.1:$API_PORT/api/health"
    "$VENV_PY" -m cryptaloom "${API_ARGS[@]}" &
    API_PID=$!
fi

if [ "$API_ONLY" -eq 1 ]; then
    wait "$API_PID"
    exit 0
fi

echo "==> web  http://127.0.0.1:5173  (proxying /api to 127.0.0.1:$API_PORT)"
npm run dev
