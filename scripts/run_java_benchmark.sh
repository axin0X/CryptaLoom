#!/usr/bin/env bash
# Java-only CryptaLoom detection benchmark (v1.4.6).
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo"

split="${1:-all}"
output="${2:-$repo/docs/reports/benchmarks/java-latest.json}"
python="$repo/.venv/bin/python"
if [[ ! -x "$python" ]]; then
  python="python3"
fi

"$python" scripts/benchmark_java.py --split "$split" --output "$output"
