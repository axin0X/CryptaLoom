#!/usr/bin/env bash
# Create the local development environment for CryptaLoom (Linux/macOS).
# Windows users: use scripts/bootstrap.ps1 instead.
#
# Usage:
#   bash scripts/bootstrap.sh
#   bash scripts/bootstrap.sh --skip-web
#   PYTHON=python3.14 bash scripts/bootstrap.sh --recreate
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

PYTHON="${PYTHON:-python3}"
VENV_DIR="$REPO_ROOT/.venv"
SKIP_WEB=0
RECREATE=0

for arg in "$@"; do
    case "$arg" in
        --skip-web) SKIP_WEB=1 ;;
        --recreate) RECREATE=1 ;;
        -h | --help)
            sed -n '2,10p' "$0"
            exit 0
            ;;
        *)
            echo "unknown argument: $arg" >&2
            exit 2
            ;;
    esac
done

step() { printf '\n==> %s\n' "$1"; }

if [ "$RECREATE" -eq 1 ] && [ -d "$VENV_DIR" ]; then
    step "Removing existing .venv"
    rm -rf "$VENV_DIR"
fi

if [ ! -x "$VENV_DIR/bin/python" ]; then
    if ! command -v "$PYTHON" >/dev/null 2>&1; then
        echo "error: $PYTHON not found. Install Python 3.14+ and re-run." >&2
        exit 1
    fi
    step "Creating virtual environment in .venv using $PYTHON"
    "$PYTHON" -m venv "$VENV_DIR"
fi

VENV_PY="$VENV_DIR/bin/python"

PY_VERSION="$("$VENV_PY" -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
MAJOR="${PY_VERSION%%.*}"
MINOR="${PY_VERSION#*.}"
if [ "$MAJOR" -lt 3 ] || { [ "$MAJOR" -eq 3 ] && [ "$MINOR" -lt 14 ]; }; then
    echo "error: Python $PY_VERSION detected, 3.14+ required." >&2
    exit 1
fi
echo ".venv Python version: $PY_VERSION"

step "Upgrading pip"
"$VENV_PY" -m pip install --upgrade pip

step "Installing pinned development toolchain (requirements-dev.txt)"
"$VENV_PY" -m pip install -r requirements-dev.txt

step "Installing cryptaloom in editable mode"
"$VENV_PY" -m pip install -e . --no-deps

if [ "$SKIP_WEB" -eq 1 ]; then
    echo "Skipping npm workspace (--skip-web)."
else
    if ! command -v npm >/dev/null 2>&1; then
        echo "error: npm not found. Install Node.js 26 LTS or pass --skip-web." >&2
        exit 1
    fi
    step "Installing npm workspace dependencies"
    if [ -f package-lock.json ]; then
        npm ci
    else
        npm install
    fi
fi

step "Verifying the installation"
"$VENV_PY" -m cryptaloom --version

printf '\nBootstrap complete.\nNext: bash scripts/check.sh\n'
