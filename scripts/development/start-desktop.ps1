<#
.SYNOPSIS
    Start the Guardian AI desktop frontend (Vite dev server or Tauri 2 desktop app).
#>
param(
    [switch]$Tauri
)

$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
if (-not $env:CARGO_TARGET_DIR) {
    $env:CARGO_TARGET_DIR = Join-Path $RepoRoot ".cargo-target"
}

Push-Location $RepoRoot
try {
    if ($Tauri) {
        npm --workspace @guardian/desktop run tauri dev
    }
    else {
        npm run dev:desktop
    }
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
