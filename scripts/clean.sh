#!/usr/bin/env bash
# Remove generated artifacts from the working tree (Linux/macOS).
# Usage: bash scripts/clean.sh [--all]
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

ALL=0
for arg in "$@"; do
    case "$arg" in
        --all) ALL=1 ;;
        *)
            echo "unknown argument: $arg" >&2
            exit 2
            ;;
    esac
done

TARGETS=(
    .pytest_cache
    .ruff_cache
    .mypy_cache
    .coverage
    coverage.xml
    htmlcov
    build
    dist
    apps/web/dist
    apps/web/coverage
)

if [ "$ALL" -eq 1 ]; then
    TARGETS+=(.venv node_modules apps/web/node_modules)
fi

for target in "${TARGETS[@]}"; do
    if [ -e "$target" ]; then
        echo "removing $target"
        rm -rf "$target"
    fi
done

find src -type d -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true

printf 'Clean complete.\n'
