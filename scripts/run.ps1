# Start Eva from source.
#   powershell -ExecutionPolicy Bypass -File scripts\run.ps1            # real data in %LOCALAPPDATA%\Eva
#   powershell -ExecutionPolicy Bypass -File scripts\run.ps1 -DataDir D:\eva-demo-data   # separate data folder
param([string]$DataDir)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if ($DataDir) { $env:EVA_DATA_DIR = $DataDir }
$env:PYTHONPATH = (Resolve-Path 'src').Path
& .\.venv\Scripts\pythonw.exe -m eva
