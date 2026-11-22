#Requires -Version 5.1
<#
.SYNOPSIS
    Create the local development environment for CryptaLoom.

.DESCRIPTION
    Creates .venv, installs the pinned Python toolchain, installs the project in
    editable mode and (unless -SkipWeb) installs the npm workspace.

    Works with Windows PowerShell 5.1 and PowerShell 7+. No administrator rights,
    no WSL, no Docker and no activated virtual environment are required.

.PARAMETER BasePython
    Base interpreter used to create .venv (e.g. "py -3.11", "python3.12").
    Defaults to the "py" launcher, then "python" from PATH.

.PARAMETER SkipWeb
    Skip the npm workspace install.

.PARAMETER Recreate
    Delete and recreate .venv before installing.

.EXAMPLE
    .\scripts\bootstrap.ps1

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\bootstrap.ps1 -Recreate
#>
[CmdletBinding()]
param(
    [string]$BasePython = '',
    [switch]$SkipWeb,
    [switch]$Recreate
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $RepoRoot

$VenvDir = Join-Path $RepoRoot '.venv'
$VenvPython = Join-Path $VenvDir 'Scripts\python.exe'
$Requirements = Join-Path $RepoRoot 'requirements-dev.txt'

function Write-Step {
    param([string]$Text)
    Write-Host ''
    Write-Host "==> $Text" -ForegroundColor Cyan
}

function Assert-LastExitCode {
    param([string]$Step)
    if ($null -ne $LASTEXITCODE -and $LASTEXITCODE -ne 0) {
        throw "Step failed (exit $LASTEXITCODE): $Step"
    }
}

if ($Recreate -and (Test-Path -LiteralPath $VenvDir)) {
    Write-Step 'Removing existing .venv'
    Remove-Item -LiteralPath $VenvDir -Recurse -Force
}

if (-not (Test-Path -LiteralPath $VenvPython)) {
    if ($BasePython -ne '') {
        $Launcher = $BasePython
    }
    elseif (Get-Command py -ErrorAction SilentlyContinue) {
        $Launcher = 'py'
    }
    elseif (Get-Command python -ErrorAction SilentlyContinue) {
        $Launcher = 'python'
    }
    else {
        throw 'Python 3.11+ was not found. Install it from https://www.python.org/downloads/ and re-run.'
    }

    Write-Step "Creating virtual environment in .venv using '$Launcher'"
    # Split "py -3.11" style values into executable + argument array so the
    # command is invoked without shell string evaluation.
    $LauncherExe = $Launcher
    $LauncherArgs = @()
    if ($Launcher -match '\s') {
        $LauncherTokens = $Launcher -split '\s+'
        $LauncherExe = $LauncherTokens[0]
        if ($LauncherTokens.Count -gt 1) {
            $LauncherArgs = $LauncherTokens[1..($LauncherTokens.Count - 1)]
        }
    }
    & $LauncherExe @LauncherArgs -m venv $VenvDir
    Assert-LastExitCode 'python -m venv .venv'
}
else {
    Write-Host 'Existing .venv found, reusing it.' -ForegroundColor DarkGray
}

$VersionText = & $VenvPython -c "import sys; print('%d.%d' % sys.version_info[:2])"
Assert-LastExitCode 'python --version'
if ([version]$VersionText -lt [version]'3.11') {
    throw "Python $VersionText detected in .venv, but 3.11+ is required. Re-run with -Recreate -BasePython 'py -3.13'."
}
Write-Host ".venv Python version: $VersionText" -ForegroundColor DarkGray

Write-Step 'Upgrading pip'
& $VenvPython -m pip install --upgrade pip
Assert-LastExitCode 'pip install --upgrade pip'

Write-Step 'Installing pinned development toolchain (requirements-dev.txt)'
& $VenvPython -m pip install -r $Requirements
Assert-LastExitCode 'pip install -r requirements-dev.txt'

Write-Step 'Installing cryptaloom in editable mode'
& $VenvPython -m pip install -e . --no-deps
Assert-LastExitCode 'pip install -e .'

if ($SkipWeb) {
    Write-Host ''
    Write-Host 'Skipping npm workspace (-SkipWeb).' -ForegroundColor DarkGray
}
else {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        throw 'npm was not found. Install Node.js 22 LTS (which includes npm) and re-run, or pass -SkipWeb.'
    }
    $LockFile = Join-Path $RepoRoot 'package-lock.json'
    Write-Step 'Installing npm workspace dependencies'
    if (Test-Path -LiteralPath $LockFile) {
        & npm ci
        Assert-LastExitCode 'npm ci'
    }
    else {
        & npm install
        Assert-LastExitCode 'npm install'
    }
}

Write-Step 'Verifying the installation'
& $VenvPython -m cryptaloom --version
Assert-LastExitCode 'python -m cryptaloom --version'

Write-Host ''
Write-Host 'Bootstrap complete.' -ForegroundColor Green
Write-Host 'Next: .\scripts\check.ps1   (lint + format + types + tests + web build)'
