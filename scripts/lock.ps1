# Regenerate the hash-pinned lock files after editing requirements\*.in.
# Then verify wheels:  .\.venv\Scripts\python.exe scripts\check_wheels.py --python 3.14 --lock requirements\runtime.lock --lock requirements\dev.lock
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$env:PIP_DISABLE_PIP_VERSION_CHECK = '1'
$common = @('--quiet', '--generate-hashes', '--strip-extras', '--allow-unsafe', '--no-emit-index-url')
& .\.venv\Scripts\pip-compile.exe @common -o requirements\runtime.lock requirements\runtime.in
if ($LASTEXITCODE -ne 0) { throw 'runtime lock failed' }
& .\.venv\Scripts\pip-compile.exe @common -o requirements\dev.lock requirements\dev.in
if ($LASTEXITCODE -ne 0) { throw 'dev lock failed' }
