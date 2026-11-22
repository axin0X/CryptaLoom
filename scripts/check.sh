#!/usr/bin/env bash
# Run every quality gate: lint, format, types, tests, web build.
# This mirrors .github/workflows/ci.yml. Usage: bash scripts/check.sh [--skip-web]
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

if [ "$SKIP_WEB" -eq 1 ]; then
    bash scripts/lint.sh --skip-web
    bash scripts/test.sh --skip-web
else
    bash scripts/lint.sh
    bash scripts/test.sh
    printf '\n==> web build (tsc + vite)\n'
    npm run build
fi

printf '\nCHECK PASSED: every gate is green.\n'
