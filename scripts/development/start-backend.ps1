<#
.SYNOPSIS
    Start the Guardian AI FastAPI backend locally on 127.0.0.1:8765.
#>
$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$BackendDir = Join-Path $RepoRoot "apps\backend"
$PythonExe = Join-Path $BackendDir ".venv\Scripts\python.exe"

if (-not (Test-Path $PythonExe)) {
    throw "Backend virtualenv not found at $PythonExe. Run setup first (see apps/backend/README.md)."
}

Push-Location $BackendDir
try {
    & $PythonExe -m uvicorn guardian.main:app --host 127.0.0.1 --port 8765 --reload
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
