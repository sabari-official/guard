<#
.SYNOPSIS
    Create a consistent Guardian AI SQLite database, logs, and artifact backup ZIP.
#>
param(
    [string]$DataDir = (Join-Path $env:LOCALAPPDATA "GuardianAI\guardian-ai"),
    [string]$OutputZip = ""
)

$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$PythonExe = Join-Path $RepoRoot "apps\backend\.venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    throw "Backend virtualenv python not found at $PythonExe."
}

if (-not $OutputZip) {
    $Stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $OutputZip = Join-Path $RepoRoot "artifacts\backups\guardian-backup-$Stamp.zip"
}

$Env:PYTHONPATH = (Join-Path $RepoRoot "apps\guardian-cli")
& $PythonExe -m guardian_cli.main --json backup --data-dir $DataDir --output $OutputZip
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
