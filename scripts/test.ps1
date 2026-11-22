#Requires -Version 5.1
<#
.SYNOPSIS
    Run the CryptaLoom test suites (pytest with coverage, plus Vitest).

.PARAMETER SkipWeb
    Only run the Python suite.

.PARAMETER CoverageThreshold
    Minimum total Python coverage percentage. Defaults to 85.

.EXAMPLE
    .\scripts\test.ps1

.EXAMPLE
    .\scripts\test.ps1 -SkipWeb -CoverageThreshold 80
#>
[CmdletBinding()]
param(
    [switch]$SkipWeb,
    [int]$CoverageThreshold = 85
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $RepoRoot

$VenvPython = Join-Path $RepoRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $VenvPython)) {
    throw 'Missing .venv. Run .\scripts\bootstrap.ps1 first.'
}

# Keep pytest's temporary trees inside the repository: on Windows the system temp
# directory is scanned by security tooling, and its cleanup of ~250 files per run
# can be blocked mid-session (surfacing as a spurious unclosed-handle warning).
$PytestBaseTemp = Join-Path $RepoRoot 'build\pytest-tmp'
New-Item -ItemType Directory -Force -Path $PytestBaseTemp > $null

Write-Host ''
Write-Host '==> pytest' -ForegroundColor Cyan
& $VenvPython -m pytest --cov --cov-report=term-missing "--cov-fail-under=$CoverageThreshold" "--basetemp=$PytestBaseTemp"
if ($null -ne $LASTEXITCODE -and $LASTEXITCODE -ne 0) {
    Write-Host 'FAILED: pytest' -ForegroundColor Red
    exit 1
}

if ($SkipWeb) {
    Write-Host ''
    Write-Host 'Skipping Web UI tests (-SkipWeb).' -ForegroundColor DarkGray
}
else {
    Write-Host ''
    Write-Host '==> vitest' -ForegroundColor Cyan
    & npm run test
    if ($null -ne $LASTEXITCODE -and $LASTEXITCODE -ne 0) {
        Write-Host 'FAILED: vitest' -ForegroundColor Red
        exit 1
    }
}

Write-Host ''
Write-Host 'All test gates passed.' -ForegroundColor Green
