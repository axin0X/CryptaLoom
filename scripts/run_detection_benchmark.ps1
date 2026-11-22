<#
.SYNOPSIS
    Run the CryptaLoom detection benchmark (v1.1.3).

.DESCRIPTION
    Scores the detection engine against the hand-annotated corpus in
    benchmarks/annotations. Writes a JSON result with numerators and
    denominators for every metric. This is a measurement entry point, not a
    pass/fail gate.

.PARAMETER Split
    development, heldout, or all (default all).

.PARAMETER Output
    Destination JSON file. Defaults to docs/reports/benchmarks/detection-latest.json.

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File scripts/run_detection_benchmark.ps1
#>
[CmdletBinding()]
param(
    [ValidateSet('development', 'heldout', 'all')]
    [string]$Split = 'all',
    [string]$Output = ''
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$python = Join-Path $repo '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    $python = 'python'
}
if (-not $Output) {
    $Output = Join-Path $repo 'docs\reports\benchmarks\detection-latest.json'
}

Push-Location $repo
try {
    & $python (Join-Path $repo 'scripts\benchmark_detection.py') --split $Split --output $Output
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
