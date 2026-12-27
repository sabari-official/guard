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
    $RepoEscaped = [regex]::Escape($RepoRoot.Path)
    $ExistingDev = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
        $_.CommandLine -and (
            ($_.ProcessName -eq "guardian-desktop.exe" -and $_.CommandLine -match $RepoEscaped) -or
            ($_.ProcessName -eq "python.exe" -and $_.CommandLine -match "-m guardian\.sidecar") -or
            ($_.ProcessName -eq "node.exe" -and $_.CommandLine -match $RepoEscaped -and $_.CommandLine -match "vite\\bin\\vite\.js|@tauri-apps\\cli\\tauri\.js")
        )
    }
    if ($ExistingDev) {
        Write-Host "==> Stopping existing Code-Guardian dev process(es) before restarting..." -ForegroundColor Yellow
        $ExistingDev | ForEach-Object {
            Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
        }
        Start-Sleep -Milliseconds 500
    }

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
