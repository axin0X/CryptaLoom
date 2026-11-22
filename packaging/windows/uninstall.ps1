<#  CryptaLoom Windows uninstaller
    Removes the application and its PATH entry.
    User data is kept unless -PurgeData. #>
[CmdletBinding()]
param([switch]$PurgeData)

$ErrorActionPreference = "Stop"
$InstallRoot = Join-Path $env:LOCALAPPDATA "Programs\CryptaLoom"
$BinDir = Join-Path $InstallRoot "bin"
$expectedRoot = Join-Path $env:LOCALAPPDATA "Programs\CryptaLoom"

if ([string]::IsNullOrWhiteSpace($InstallRoot) -or
    [IO.Path]::GetFullPath($InstallRoot) -ne [IO.Path]::GetFullPath($expectedRoot)) {
    throw "Refusing to remove an unexpected install root: $InstallRoot"
}

if (Test-Path -LiteralPath $InstallRoot) {
    Remove-Item -LiteralPath $InstallRoot -Recurse -Force
    Write-Host "Removed $InstallRoot"
}

$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
if ($userPath) {
    $parts = @($userPath -split ";" | Where-Object { $_ -and $_ -ne $BinDir })
    [Environment]::SetEnvironmentVariable("Path", ($parts -join ";"), "User")
}

if ($PurgeData) {
    $data = Join-Path $env:LOCALAPPDATA "CryptaLoom"
    if (Test-Path -LiteralPath $data) {
        $resolved = (Resolve-Path -LiteralPath $data).Path
        $expected = Join-Path (Resolve-Path -LiteralPath $env:LOCALAPPDATA).Path "CryptaLoom"
        if ($resolved -ne $expected) {
            throw "Refusing to purge an unexpected data path: $resolved"
        }
        Remove-Item -LiteralPath $resolved -Recurse -Force
        Write-Host "Purged $resolved"
    }
} else {
    Write-Host "User data kept at $(Join-Path $env:LOCALAPPDATA 'CryptaLoom')"
}
