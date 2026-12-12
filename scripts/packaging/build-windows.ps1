<#
.SYNOPSIS
    Build or verify the single-download Windows solo-developer Guardian AI installer.
#>
param(
    [switch]$CheckOnly
)

$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$PythonExe = Join-Path $RepoRoot "apps\backend\.venv\Scripts\python.exe"
$SidecarScript = Join-Path $RepoRoot "infrastructure\packaging\backend-sidecar\build-sidecar.py"
$TauriBinDir = Join-Path $RepoRoot "apps\desktop\src-tauri\binaries"
$BundleOverlay = Join-Path $RepoRoot "infrastructure\packaging\desktop\tauri.bundle.windows.json"
$ReleaseOutDir = Join-Path $RepoRoot "artifacts\release"

if (-not (Test-Path $PythonExe)) {
    throw "Backend virtualenv python not found at $PythonExe."
}

if ($CheckOnly) {
    Write-Host "==> Verifying Windows sidecar packaging entrypoints..." -ForegroundColor Cyan
    & $PythonExe $SidecarScript --repo-root $RepoRoot --output-dir $TauriBinDir --check-only
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host "==> Verifying frontend production bundle..." -ForegroundColor Cyan
    npm run build
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host "Windows packaging dry-run check passed." -ForegroundColor Green
    exit 0
}

Write-Host "==> Building bundled Windows sidecars (PyInstaller)..." -ForegroundColor Cyan
& $PythonExe $SidecarScript --repo-root $RepoRoot --output-dir $TauriBinDir
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> Building frontend assets..." -ForegroundColor Cyan
npm run build
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> Building Tauri Windows installer (NSIS Setup.exe & MSI)..." -ForegroundColor Cyan
Push-Location (Join-Path $RepoRoot "apps\desktop")
try {
    npx tauri build --config $BundleOverlay
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
finally {
    Pop-Location
}

New-Item -ItemType Directory -Force -Path $ReleaseOutDir | Out-Null
$BundleRoot = Join-Path $RepoRoot "apps\desktop\src-tauri\target\release\bundle"
if (Test-Path $BundleRoot) {
    Get-ChildItem -Recurse -File $BundleRoot -Include *.exe, *.msi | Copy-Item -Destination $ReleaseOutDir -Force
}

$ChecksumsPath = Join-Path $ReleaseOutDir "checksums.txt"
Get-ChildItem -File $ReleaseOutDir -Exclude checksums.txt | ForEach-Object {
    $hash = (Get-FileHash -Algorithm SHA256 -Path $_.FullName).Hash.ToLowerInvariant()
    "$hash  $($_.Name)"
} | Set-Content -Path $ChecksumsPath -Encoding UTF8

Write-Host "Windows release artifacts written to $ReleaseOutDir" -ForegroundColor Green
