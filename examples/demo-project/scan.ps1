#requires -Version 5.1
[CmdletBinding()]
param(
    [string]$DataDir = ""
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$demoRoot = (Resolve-Path $PSScriptRoot).Path
$cli = Join-Path $repoRoot ".venv\Scripts\cryptaloom.exe"
if (-not (Test-Path -LiteralPath $cli)) {
    $cli = "cryptaloom"
}
if (-not $DataDir) {
    $DataDir = Join-Path $repoRoot "build\demo-data"
}
$env:CRYPTALOOM_DATA_DIR = $DataDir

Write-Output "data dir: $DataDir"
& $cli doctor

$projects = & $cli project list --json | ConvertFrom-Json
$project = $projects | Where-Object { $_.root_path -eq $demoRoot } | Select-Object -First 1
if (-not $project) {
    $project = & $cli project add $demoRoot --name cryptaloom-demo --json | ConvertFrom-Json
}

$scan = & $cli scan $project.project_id --json | ConvertFrom-Json
$outDir = Join-Path $repoRoot "build\demo-report"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null

foreach ($format in @("json", "html", "sarif", "cbom")) {
    $extension = if ($format -eq "cbom") { "cbom" } else { $format }
    & $cli report $scan.scan_id --format $format --output (Join-Path $outDir "demo.$extension") | Out-Null
}

Write-Output ""
Write-Output "project: $($project.project_id)"
Write-Output "scan:    $($scan.scan_id)"
Write-Output "files:   $($scan.summary.files_scanned) scanned / $($scan.summary.files_parsed) parsed"
Write-Output "findings: $($scan.summary.findings_total) total / $($scan.summary.findings_confirmed) confirmed / $($scan.summary.findings_candidate) candidate / $($scan.summary.findings_unknown) unknown"
Write-Output "assets:  $($scan.summary.assets_total)"
Write-Output "reports: $outDir"
