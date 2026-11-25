<#>
.SYNOPSIS
    Run the Java-only CryptaLoom detection benchmark (v1.4.6).

.DESCRIPTION
    Scores Java source parse coverage, call-site detection, semantic usage,
    library attribution and Provider attribution against the Java benchmark
    corpus. Java metrics are written to a separate report and are never
    averaged with Python/C/C++.

.PARAMETER Split
    development, heldout, or all (default all).

.PARAMETER Output
    Destination JSON file. Defaults to docs/reports/benchmarks/java-latest.json.

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File scripts/run_java_benchmark.ps1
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
    $Output = Join-Path $repo 'docs\reports\benchmarks\java-latest.json'
}

Push-Location $repo
try {
    & $python (Join-Path $repo 'scripts\benchmark_java.py') --split $Split --output $Output
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
