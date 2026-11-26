#!/usr/bin/env bash
# Official CryptaLoom demo on Linux/macOS.
# Uses a private data directory so your normal CryptaLoom database is untouched.
set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cli=${CRYPTALOOM_BIN:-cryptaloom}
data_dir=${CRYPTALOOM_DATA_DIR:-"$repo_root/build/demo-data"}
report_dir=${CRYPTALOOM_REPORT_DIR:-"$repo_root/build/demo-report"}

mkdir -p "$data_dir" "$report_dir"
export CRYPTALOOM_DATA_DIR="$data_dir"

echo "data:   $data_dir"
echo "reports: $report_dir"
"$cli" doctor

project_json=$("$cli" project add "$repo_root/examples/demo-project" --name cryptaloom-demo --json)
project_id=$(printf '%s' "$project_json" | python3 -c 'import json, sys; print(json.load(sys.stdin)["project_id"])')

scan_json=$("$cli" scan "$project_id" --json)
scan_id=$(printf '%s' "$scan_json" | python3 -c 'import json, sys; print(json.load(sys.stdin)["scan_id"])')

"$cli" report "$scan_id" --format json --output "$report_dir/demo.json"
"$cli" report "$scan_id" --format html --output "$report_dir/demo.html"
"$cli" report "$scan_id" --format sarif --output "$report_dir/demo.sarif"
"$cli" report "$scan_id" --format cbom --output "$report_dir/demo.cdx.json"

printf '%s' "$scan_json" | python3 -c '
import json, sys
summary = json.load(sys.stdin)["summary"]
print(
    "summary: {files_scanned} files scanned / {files_parsed} parsed; "
    "{findings_total} findings ({findings_confirmed} confirmed, "
    "{findings_candidate} candidate, {findings_unknown} unknown); "
    "{assets_total} assets".format(**summary)
)
'
echo "project: $project_id"
echo "scan:    $scan_id"
