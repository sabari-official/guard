<#
.SYNOPSIS
    Check local Windows prerequisites for Guardian AI development.
#>
$ErrorActionPreference = "Stop"

Write-Host "==> Checking Guardian AI prerequisites..." -ForegroundColor Cyan

$tools = @(
    @{ Name = "git"; Cmd = { git --version } },
    @{ Name = "python"; Cmd = { python --version } },
    @{ Name = "node"; Cmd = { node --version } },
    @{ Name = "npm"; Cmd = { npm --version } },
    @{ Name = "rustc"; Cmd = { rustc --version } },
    @{ Name = "cargo"; Cmd = { cargo --version } },
    @{ Name = "docker"; Cmd = { docker --version } }
)

foreach ($tool in $tools) {
    try {
        $ver = & $tool.Cmd 2>&1
        Write-Host "[OK]   $($tool.Name): $ver" -ForegroundColor Green
    }
    catch {
        Write-Host "[MISS] $($tool.Name): not found in PATH" -ForegroundColor Yellow
    }
}

Get-PSDrive C, D -ErrorAction SilentlyContinue |
    Format-Table Name, @{ N = "FreeGB"; E = { [math]::Round($_.Free / 1GB, 2) } }
