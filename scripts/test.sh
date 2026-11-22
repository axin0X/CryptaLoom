#!/usr/bin/env bash
# Run the CryptaLoom test suites (pytest with coverage, plus Vitest).
# Usage: bash scripts/test.sh [--skip-web] [--coverage-threshold 85]
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

SKIP_WEB=0
THRESHOLD=85
while [ "$#" -gt 0 ]; do
    case "$1" in
        --skip-web)
            SKIP_WEB=1
            shift
            ;;
        --coverage-threshold)
            THRESHOLD="${2:-85}"
            shift 2
            ;;
        *)
            echo "unknown argument: $1" >&2
            exit 2
            ;;
    esac
done

VENV_PY="$REPO_ROOT/.venv/bin/python"
if [ ! -x "$VENV_PY" ]; then
    echo "error: missing .venv. Run bash scripts/bootstrap.sh first." >&2
    exit 1
fi

step() { printf '\n==> %s\n' "$1"; }

# Keep pytest's temporary trees inside the repository so a restricted /tmp
# (containers, sandboxes, Windows security tooling) cannot break collection.
mkdir -p "$REPO_ROOT/build"
step "pytest"
"$VENV_PY" -m pytest --cov --cov-report=term-missing "--cov-fail-under=$THRESHOLD" \
    --basetemp="$REPO_ROOT/build/pytest-tmp"

if [ "$SKIP_WEB" -eq 1 ]; then
    echo "Skipping Web UI tests (--skip-web)."
else
    step "vitest"
    npm run test
fi

printf '\nAll test gates passed.\n'
