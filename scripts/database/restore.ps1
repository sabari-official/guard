<#
.SYNOPSIS
    Verify SHA-256 manifest and restore a Guardian AI SQLite + artifact backup ZIP.
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$ArchiveZip,
    [string]$DataDir = (Join-Path $env:LOCALAPPDATA "GuardianAI\guardian-ai"),
    [switch]$Overwrite
)

$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$PythonExe = Join-Path $RepoRoot "apps\backend\.venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    throw "Backend virtualenv python not found at $PythonExe."
}

$Env:PYTHONPATH = (Join-Path $RepoRoot "apps\guardian-cli")
$ArgsList = @("-m", "guardian_cli.main", "--json", "restore", "--archive", $ArchiveZip, "--data-dir", $DataDir)
if ($Overwrite) {
    $ArgsList += "--overwrite"
}

& $PythonExe @ArgsList
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
