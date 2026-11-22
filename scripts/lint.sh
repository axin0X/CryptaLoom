#!/usr/bin/env bash
# Static analysis for CryptaLoom (Linux/macOS): ruff, mypy, eslint, prettier.
# Usage: bash scripts/lint.sh [--skip-web]
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

SKIP_WEB=0
for arg in "$@"; do
    case "$arg" in
        --skip-web) SKIP_WEB=1 ;;
        *)
            echo "unknown argument: $arg" >&2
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

step "ruff check"
"$VENV_PY" -m ruff check .

step "ruff format --check"
"$VENV_PY" -m ruff format --check .

step "mypy"
"$VENV_PY" -m mypy

if [ "$SKIP_WEB" -eq 1 ]; then
    echo "Skipping Web UI gates (--skip-web)."
else
    step "eslint"
    npm run lint

    step "prettier --check"
    npm run format:check
fi

printf '\nAll lint gates passed.\n'
