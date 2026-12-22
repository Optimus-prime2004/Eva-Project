# Start Eva from source.
#   powershell -ExecutionPolicy Bypass -File scripts\run.ps1            # your data in %LOCALAPPDATA%\Eva
#   powershell -ExecutionPolicy Bypass -File scripts\run.ps1 -Demo      # synthetic data, no real authentication
#   powershell -ExecutionPolicy Bypass -File scripts\run.ps1 -DataDir D:\eva-test-data   # another folder
# A demo keeps its data in %LOCALAPPDATA%\Eva-Demo and refuses a folder that holds normal data.
param([string]$DataDir, [switch]$Demo)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if ($DataDir) { $env:EVA_DATA_DIR = $DataDir }
$env:PYTHONPATH = (Resolve-Path 'src').Path
$more = @()
if ($Demo) { $more = @('--demo') }
& .\.venv\Scripts\pythonw.exe -m eva @more
