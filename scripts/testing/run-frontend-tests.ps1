<#
.SYNOPSIS
    Run frontend build, TypeScript typecheck, ESLint, Prettier check, and Vitest.
#>
$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")

Write-Host "==> Running frontend checks (build, typecheck, lint, format, test)..." -ForegroundColor Cyan
Push-Location $RepoRoot
try {
    npm run build
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    npm run typecheck
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    npm run lint
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    npm run format:check
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    npm run test
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
finally {
    Pop-Location
}
