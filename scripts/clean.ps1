#Requires -Version 5.1
<#
.SYNOPSIS
    Remove generated artifacts from the working tree.

.PARAMETER All
    Also delete .venv, node_modules and the npm cache for the workspace.
    Takes longer to restore; useful when the toolchain is corrupted.

.EXAMPLE
    .\scripts\clean.ps1

.EXAMPLE
    .\scripts\clean.ps1 -All
#>
[CmdletBinding()]
param(
    [switch]$All
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $RepoRoot

$Targets = @(
    '.pytest_cache'
    '.ruff_cache'
    '.mypy_cache'
    '.coverage'
    'coverage.xml'
    'htmlcov'
    'build'
    'dist'
    'apps/web/dist'
    'apps/web/coverage'
    '*.egg-info'
)

if ($All) {
    $Targets += @('.venv', 'node_modules', 'apps/web/node_modules')
}

foreach ($Target in $Targets) {
    $Path = Join-Path $RepoRoot $Target
    if (Test-Path -LiteralPath $Path) {
        Write-Host "removing $Target" -ForegroundColor DarkGray
        Remove-Item -LiteralPath $Path -Recurse -Force
    }
}

# Remove Python bytecode caches inside the source tree only.
Get-ChildItem -LiteralPath (Join-Path $RepoRoot 'src') -Recurse -Directory -Filter '__pycache__' -ErrorAction SilentlyContinue |
    ForEach-Object { Remove-Item -LiteralPath $_.FullName -Recurse -Force }

Write-Host 'Clean complete.' -ForegroundColor Green
