# Eva development setup (Windows PowerShell 5.1+). Run from the project root:
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
# Requires Python 3.14 installed for the current user (see README.md). Installs nothing globally.
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)

$py = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python314\python.exe'
if (-not (Test-Path $py)) { throw "Python 3.14 not found at $py. Install it first (README.md)." }

if (-not (Test-Path '.venv\Scripts\python.exe')) {
    & $py -m venv .venv
}
$env:PIP_DISABLE_PIP_VERSION_CHECK = '1'
# Hash-checked, binary-only install from the lock files.
& .\.venv\Scripts\python.exe -m pip install --require-hashes --only-binary ':all:' `
    -r requirements\runtime.lock -r requirements\dev.lock
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
& .\.venv\Scripts\python.exe -c "import sys, PySide6; print('Python', sys.version.split()[0], '| PySide6', PySide6.__version__)"
