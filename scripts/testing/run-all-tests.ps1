<#
.SYNOPSIS
    Run all Guardian AI backend, frontend, and Tauri Rust checks in sequence.
#>
$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")

& (Join-Path $PSScriptRoot "run-backend-tests.ps1")
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

& (Join-Path $PSScriptRoot "run-frontend-tests.ps1")
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> Running Tauri Rust checks (cargo test)..." -ForegroundColor Cyan
if (-not $env:CARGO_TARGET_DIR) {
    $env:CARGO_TARGET_DIR = Join-Path $RepoRoot ".cargo-target"
}
Push-Location (Join-Path $RepoRoot "apps\desktop\src-tauri")
try {
    cargo test
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
finally {
    Pop-Location
}

Write-Host "All Guardian AI checks passed." -ForegroundColor Green
