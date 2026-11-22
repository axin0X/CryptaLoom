#Requires -Version 5.1
<#
.SYNOPSIS
    Run every quality gate: lint, format, types, tests, web build.

.DESCRIPTION
    This is the script CI mirrors on windows-latest and ubuntu-latest. It fails
    fast: the first failing gate determines the exit code.

.PARAMETER SkipWeb
    Only run the Python gates and skip the Web UI build.

.EXAMPLE
    .\scripts\check.ps1
#>
[CmdletBinding()]
param(
    [switch]$SkipWeb
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $RepoRoot

$lintArgs = @{}
$testArgs = @{}
if ($SkipWeb) {
    $lintArgs['SkipWeb'] = $true
    $testArgs['SkipWeb'] = $true
}

& (Join-Path $PSScriptRoot 'lint.ps1') @lintArgs
if ($null -ne $LASTEXITCODE -and $LASTEXITCODE -ne 0) { exit 1 }

& (Join-Path $PSScriptRoot 'test.ps1') @testArgs
if ($null -ne $LASTEXITCODE -and $LASTEXITCODE -ne 0) { exit 1 }

if (-not $SkipWeb) {
    Write-Host ''
    Write-Host '==> web build (tsc + vite)' -ForegroundColor Cyan
    & npm run build
    if ($null -ne $LASTEXITCODE -and $LASTEXITCODE -ne 0) {
        Write-Host 'FAILED: web build' -ForegroundColor Red
        exit 1
    }
}

Write-Host ''
Write-Host 'CHECK PASSED: every gate is green.' -ForegroundColor Green
