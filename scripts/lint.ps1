#Requires -Version 5.1
<#
.SYNOPSIS
    Static analysis for CryptaLoom: ruff (lint + format) and mypy, plus the
    Web UI lint/format gates.

.PARAMETER SkipWeb
    Only run the Python gates.

.EXAMPLE
    .\scripts\lint.ps1
#>
[CmdletBinding()]
param(
    [switch]$SkipWeb
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $RepoRoot

$VenvPython = Join-Path $RepoRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $VenvPython)) {
    throw 'Missing .venv. Run .\scripts\bootstrap.ps1 first.'
}

function Invoke-Gate {
    param([string]$Name, [scriptblock]$Command)
    Write-Host ''
    Write-Host "==> $Name" -ForegroundColor Cyan
    & $Command
    Write-Host ''
    if ($null -ne $LASTEXITCODE -and $LASTEXITCODE -ne 0) {
        Write-Host "FAILED: $Name" -ForegroundColor Red
        exit 1
    }
}

Invoke-Gate 'ruff check' { & $VenvPython -m ruff check . }
Invoke-Gate 'ruff format --check' { & $VenvPython -m ruff format --check . }
Invoke-Gate 'mypy' { & $VenvPython -m mypy }

if ($SkipWeb) {
    Write-Host ''
    Write-Host 'Skipping Web UI gates (-SkipWeb).' -ForegroundColor DarkGray
}
else {
    Invoke-Gate 'eslint' { & npm run lint }
    Invoke-Gate 'prettier --check' { & npm run format:check }
}

Write-Host ''
Write-Host 'All lint gates passed.' -ForegroundColor Green
