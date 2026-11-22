#!/usr/bin/env bash
# CryptaLoom Linux per-user installer
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
WHEEL="${1:-}"
INSTALL_ROOT="${CRYPTALOOM_INSTALL_ROOT:-$HOME/.local/opt/cryptaloom}"
VENV="$INSTALL_ROOT/venv"
BIN_DIR="$HOME/.local/bin"
LAUNCHER="$BIN_DIR/cryptaloom"

case "$INSTALL_ROOT" in
  ""|"/"|"$HOME"|"$HOME/")
    printf 'Refusing unsafe install root: %s\n' "$INSTALL_ROOT" >&2
    exit 2
    ;;
esac
[[ "$INSTALL_ROOT" == /* ]] || {
  printf 'Install root must be absolute: %s\n' "$INSTALL_ROOT" >&2
  exit 2
}

if [[ -z "$WHEEL" ]]; then
  WHEEL="$(find "$SCRIPT_DIR/../.." -maxdepth 1 -type f -name 'cryptaloom-*.whl' | sort | tail -n 1)"
fi
if [[ -z "$WHEEL" || ! -f "$WHEEL" ]]; then
  printf 'No wheel found. Usage: %s <path-to-cryptaloom-*.whl>\n' "$0" >&2
  exit 2
fi

mkdir -p "$INSTALL_ROOT" "$BIN_DIR"
if [[ ! -x "$VENV/bin/python" ]]; then
  python3 -m venv "$VENV"
fi
"$VENV/bin/python" -m pip install --disable-pip-version-check --upgrade "$WHEEL"
ln -sfn "$VENV/bin/cryptaloom" "$LAUNCHER"
"$LAUNCHER" --version

printf '\nCryptaLoom installed: %s\n' "$INSTALL_ROOT"
printf 'Launcher: %s\n' "$LAUNCHER"
printf 'Data stays in: %s\n' "${XDG_DATA_HOME:-$HOME/.local/share}/cryptaloom"
case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) printf 'Add %s to PATH to run cryptaloom from any shell.\n' "$BIN_DIR" ;;
esac
printf 'Uninstall: %s [--purge-data]\n' "$SCRIPT_DIR/uninstall.sh"
