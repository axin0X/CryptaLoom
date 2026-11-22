<#  CryptaLoom Windows per-user installer
    Installs the wheel into an isolated venv and exposes cryptaloom.cmd.
    No administrator rights are required. #>
[CmdletBinding()]
param(
    [string]$Wheel,
    [string]$Python = "python",
    [switch]$NoPath
)

$ErrorActionPreference = "Stop"
$InstallRoot = Join-Path $env:LOCALAPPDATA "Programs\CryptaLoom"
$Venv = Join-Path $InstallRoot "venv"
$BinDir = Join-Path $InstallRoot "bin"
$Launcher = Join-Path $BinDir "cryptaloom.cmd"

if (-not $Wheel) {
    $candidate = Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot "..\..") -Filter "cryptaloom-*.whl" |
        Sort-Object Name -Descending | Select-Object -First 1
    if (-not $candidate) {
        throw "No wheel found. Pass -Wheel <path-to-cryptaloom-*.whl>."
    }
    $Wheel = $candidate.FullName
}
$Wheel = (Resolve-Path -LiteralPath $Wheel).Path
if (-not (Test-Path -LiteralPath $Wheel -PathType Leaf)) {
    throw "Wheel not found: $Wheel"
}

New-Item -ItemType Directory -Force -Path $InstallRoot, $BinDir | Out-Null
if (-not (Test-Path -LiteralPath (Join-Path $Venv "Scripts\python.exe"))) {
    & $Python -m venv $Venv
    if ($LASTEXITCODE -ne 0) { throw "Python venv creation failed." }
}
$VenvPython = Join-Path $Venv "Scripts\python.exe"
& $VenvPython -m pip install --disable-pip-version-check --upgrade $Wheel
if ($LASTEXITCODE -ne 0) { throw "pip install failed." }

$cmd = "@echo off`r`n`"$(Join-Path $Venv 'Scripts\cryptaloom.exe')`" %*"
Set-Content -LiteralPath $Launcher -Value $cmd -Encoding ASCII
& $Launcher --version

if (-not $NoPath) {
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $parts = @($userPath -split ";" | Where-Object { $_ })
    if ($parts -notcontains $BinDir) {
        $newPath = (@($parts) + $BinDir) -join ";"
        [Environment]::SetEnvironmentVariable("Path", $newPath, "User")
        $env:Path = "$env:Path;$BinDir"
        Write-Host "Added $BinDir to the user PATH. Open a new terminal to use 'cryptaloom'."
    }
}

Write-Host ""
Write-Host "CryptaLoom installed: $InstallRoot"
Write-Host "Launcher: $Launcher"
Write-Host "Data stays in: $(Join-Path $env:LOCALAPPDATA 'CryptaLoom')"
Write-Host "Uninstall: powershell -ExecutionPolicy Bypass -File .\uninstall.ps1 [-PurgeData]"
Write-Host "Desktop shell: install the Electron package separately, then launch CryptaLoom Desktop."
