<#
.SYNOPSIS
    Run backend Ruff lint, format check, mypy strict typecheck, and pytest (backend, CLI, perf).
#>
$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$BackendDir = Join-Path $RepoRoot "apps\backend"
$CliDir = Join-Path $RepoRoot "apps\guardian-cli"
$McpDir = Join-Path $RepoRoot "apps\mcp-server"
$PerfDir = Join-Path $RepoRoot "tests\performance"
$E2eDir = Join-Path $RepoRoot "tests\end-to-end"
$CompatDir = Join-Path $RepoRoot "tests\compatibility"
$PythonExe = Join-Path $BackendDir ".venv\Scripts\python.exe"

if (-not (Test-Path $PythonExe)) {
    throw "Backend virtualenv not found at $PythonExe. Run setup first (see apps/backend/README.md)."
}

Write-Host "==> Running backend checks (ruff, mypy, pytest)..." -ForegroundColor Cyan
Push-Location $BackendDir
try {
    & $PythonExe -m ruff check guardian tests
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    & $PythonExe -m ruff format --check guardian tests
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    & $PythonExe -m mypy guardian
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    & $PythonExe -m pytest tests $PerfDir $E2eDir $CompatDir
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
finally {
    Pop-Location
}

Write-Host "==> Running guardian-cli checks (ruff, mypy, pytest)..." -ForegroundColor Cyan
Push-Location $CliDir
try {
    & $PythonExe -m ruff check guardian_cli tests
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    & $PythonExe -m ruff format --check guardian_cli tests
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    & $PythonExe -m mypy --strict guardian_cli
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    & $PythonExe -m pytest tests
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
finally {
    Pop-Location
}

Write-Host "==> Running guardian-mcp checks (ruff, mypy, pytest)..." -ForegroundColor Cyan
Push-Location $McpDir
try {
    & $PythonExe -m ruff check guardian_mcp tests
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    & $PythonExe -m ruff format --check guardian_mcp tests
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    & $PythonExe -m mypy --strict guardian_mcp
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    & $PythonExe -m pytest tests
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
finally {
    Pop-Location
}
