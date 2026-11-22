#!/usr/bin/env bash
# CryptaLoom Linux uninstaller; user data is kept unless --purge-data.
set -euo pipefail

INSTALL_ROOT="${CRYPTALOOM_INSTALL_ROOT:-$HOME/.local/opt/cryptaloom}"
LAUNCHER="$HOME/.local/bin/cryptaloom"
DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/cryptaloom"

require_safe_path() {
  local path="$1" label="$2"
  case "$path" in
    ""|"/"|"$HOME"|"$HOME/")
      printf 'Refusing unsafe %s path: %s\n' "$label" "$path" >&2
      exit 2
      ;;
  esac
  [[ "$path" == /* ]] || {
    printf '%s path must be absolute: %s\n' "$label" "$path" >&2
    exit 2
  }
}

require_safe_path "$INSTALL_ROOT" install
require_safe_path "$DATA_DIR" data

rm -rf -- "$INSTALL_ROOT"
rm -f -- "$LAUNCHER"
printf 'Removed %s\n' "$INSTALL_ROOT"

if [[ "${1:-}" == "--purge-data" ]]; then
  rm -rf -- "$DATA_DIR"
  printf 'Purged %s\n' "$DATA_DIR"
else
  printf 'User data kept at %s\n' "$DATA_DIR"
fi
