#Requires -Version 5.1
<#
.SYNOPSIS
    Run the local API and the Web UI dev server together.

.DESCRIPTION
    The API port is fixed at 8765 because apps/web/vite.config.ts proxies /api to
    it; changing one without the other produces a UI that silently 404s.

.PARAMETER ApiOnly
    Start only the API (useful for exercising the CLI and the HTTP API directly).

.PARAMETER WebOnly
    Start only Vite, against an API you started yourself.

.PARAMETER DataDir
    Override the data directory the API uses. Defaults to the platform location.

.EXAMPLE
    .\scripts\dev.ps1

.EXAMPLE
    .\scripts\dev.ps1 -ApiOnly -DataDir C:\tmp\cc-data
#>
[CmdletBinding()]
param(
    [switch]$ApiOnly,
    [switch]$WebOnly,
    [string]$DataDir = ''
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $RepoRoot

$ApiPort = 8765
$VenvPython = Join-Path $RepoRoot '.venv\Scripts\python.exe'

if (-not $WebOnly -and -not (Test-Path -LiteralPath $VenvPython)) {
    throw 'Missing .venv. Run .\scripts\bootstrap.ps1 first.'
}
if (-not $ApiOnly -and -not (Test-Path -LiteralPath (Join-Path $RepoRoot 'node_modules'))) {
    throw 'Missing node_modules. Run npm ci first.'
}

$apiProcess = $null
try {
    if (-not $WebOnly) {
        $apiArgs = @('-m', 'cryptaloom')
        if ($DataDir) {
            $apiArgs += @('--data-dir', $DataDir)
        }
        $apiArgs += @('serve', '--port', $ApiPort, '--no-ui')

        Write-Host ''
        Write-Host "==> api  http://127.0.0.1:$ApiPort/api/health" -ForegroundColor Cyan
        $apiProcess = Start-Process -FilePath $VenvPython -ArgumentList $apiArgs -PassThru -NoNewWindow
    }

    if ($ApiOnly) {
        Write-Host 'Press Ctrl+C to stop.' -ForegroundColor DarkGray
        Wait-Process -Id $apiProcess.Id
        exit 0
    }

    Write-Host ''
    Write-Host "==> web  http://127.0.0.1:5173  (proxying /api to 127.0.0.1:$ApiPort)" -ForegroundColor Cyan
    & npm run dev
    if ($null -ne $LASTEXITCODE -and $LASTEXITCODE -ne 0) {
        Write-Host 'FAILED: npm run dev' -ForegroundColor Red
        exit 1
    }
}
finally {
    if ($null -ne $apiProcess -and -not $apiProcess.HasExited) {
        Write-Host ''
        Write-Host "stopping API (pid $($apiProcess.Id))" -ForegroundColor DarkGray
        Stop-Process -Id $apiProcess.Id -Force -Confirm:$false -ErrorAction SilentlyContinue
    }
}
