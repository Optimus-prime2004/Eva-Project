# Run every automated check: lint, format, types, tests, dependency audit.
#   powershell -ExecutionPolicy Bypass -File scripts\check.ps1 [-SkipAudit]
# pip-audit queries public vulnerability databases (network); the Eva app itself never does.
param([switch]$SkipAudit)
$ErrorActionPreference = 'Continue'
Set-Location (Split-Path $PSScriptRoot -Parent)
$venv = '.\.venv\Scripts'
$failed = @()

Write-Host '== ruff check'; & "$venv\ruff.exe" check src tests scripts; if ($LASTEXITCODE) { $failed += 'ruff check' }
Write-Host '== ruff format --check'; & "$venv\ruff.exe" format --check src tests scripts; if ($LASTEXITCODE) { $failed += 'ruff format' }
Write-Host '== mypy (strict)'; & "$venv\python.exe" -m mypy; if ($LASTEXITCODE) { $failed += 'mypy' }
Write-Host '== pytest'; & "$venv\python.exe" -m pytest; if ($LASTEXITCODE) { $failed += 'pytest' }
if (-not $SkipAudit) {
    Write-Host '== pip-audit'
    & "$venv\pip-audit.exe" --disable-pip --require-hashes -r requirements\runtime.lock -r requirements\dev.lock
    if ($LASTEXITCODE) { $failed += 'pip-audit' }
}
if ($failed.Count) { Write-Host "FAILED: $($failed -join ', ')"; exit 1 }
Write-Host 'ALL CHECKS PASSED'
