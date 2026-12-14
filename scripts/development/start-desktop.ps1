<#
.SYNOPSIS
    Start the Guardian AI Tauri 2 desktop application (with managed FastAPI sidecar) or Vite UI only.
#>
param(
    [switch]$WebOnly
)

$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
if (-not $env:CARGO_TARGET_DIR) {
    $env:CARGO_TARGET_DIR = Join-Path $RepoRoot ".cargo-target"
}

Push-Location $RepoRoot
try {
    if ($WebOnly) {
        npm run dev:desktop
    }
    else {
        npm --workspace @guardian/desktop run tauri dev
    }
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
