# Measure Eva's start-up time, memory and idle CPU: window visible, minimised and in the tray in
# a demo folder (nothing to unlock), and a normal folder as it starts: locked. The owner there is
# a software key that Windows does not know, so no Windows Hello prompt can appear.
#   powershell -ExecutionPolicy Bypass -File scripts\measure.ps1 -DataDir C:\path\to\empty-folder [-Seconds 60]
# Eva runs for real (DPAPI key, Qt's windows platform) against a throwaway data folder, which
# must be empty or missing and must not be Eva's real data folder. Only the process this
# script starts is stopped. CPU is reported two ways: as a share of one core and as a share
# of the whole machine (all logical processors).
param([Parameter(Mandatory)][string]$DataDir, [int]$Seconds = 60, [int]$Settle = 10)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$py = (Resolve-Path '.\.venv\Scripts\python.exe').Path
$pyw = (Resolve-Path '.\.venv\Scripts\pythonw.exe').Path

$data = [IO.Path]::GetFullPath($DataDir)
$real = [IO.Path]::GetFullPath((Join-Path $env:LOCALAPPDATA 'Eva'))
if ($data.TrimEnd('\') -ieq $real.TrimEnd('\') -or $data.StartsWith($real + '\', 'OrdinalIgnoreCase')) {
    throw "refusing to use Eva's real data folder"
}
if ((Test-Path $data) -and (Get-ChildItem $data -Force | Select-Object -First 1)) {
    throw 'data folder must be empty or missing'
}

Add-Type -Namespace Eva -Name Win -MemberDefinition @'
[DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
'@

# Mark the welcome tour as seen, so the measured state is the everyday one.
$seed = @'
import sys
from pathlib import Path
sys.path[:0] = ["src", "."]
from eva.core.application import EvaCore
from eva.core.clock import SystemClock
from eva.infra.paths import ensure_layout
from eva.infra.security.dpapi import DpapiKeyProtector
from eva.infra.security.keyring import KeyRing
from eva.infra.storage.store import open_store
from tests.owner import enrol
for name in ("demo", "normal"):
    layout = ensure_layout(Path(sys.argv[1]) / name)
    keyring = KeyRing.load_or_create(layout.keys, DpapiKeyProtector())
    store = open_store(layout.database, keyring, backup_dir=layout.backups, demo=name == "demo")
    core = EvaCore.create(store, SystemClock(), keyring.audit_mac, "UTC")
    if name == "normal":
        enrol(core)
    core.settings.set("ui.onboarded", True)
    store.close()
'@
$seed | & $py - $data
if ($LASTEXITCODE) { throw 'could not prepare the data folders' }

$cores = [Environment]::ProcessorCount
$env:PYTHONPATH = (Resolve-Path 'src').Path
$rows = @()

# The virtual environment's pythonw.exe is a small launcher that starts the real interpreter as
# its child; measure that child, which is Eva.
function Get-Eva($launcher) {
    $child = Get-CimInstance Win32_Process -Filter "ParentProcessId=$($launcher.Id)" |
        Where-Object { $_.Name -like 'pythonw*' } | Select-Object -First 1
    if ($child) { Get-Process -Id $child.ProcessId } else { $null }
}

function Start-Eva([string]$Folder, [string[]]$Arguments) {
    $env:EVA_DATA_DIR = Join-Path $data $Folder
    $log = Join-Path $env:EVA_DATA_DIR 'logs\eva.log'
    $before = if (Test-Path $log) { (Get-Content $log | Select-String 'app.started').Count } else { 0 }
    $clock = [Diagnostics.Stopwatch]::StartNew()
    $launcher = Start-Process -FilePath $pyw -ArgumentList (@('-m', 'eva') + $Arguments) -PassThru
    $p = $null
    $started = $null
    $window = $null
    while ($clock.Elapsed.TotalSeconds -lt 30 -and (-not $started -or ($Arguments -notcontains '--minimized' -and -not $window))) {
        Start-Sleep -Milliseconds 50
        if (-not $p) { $p = Get-Eva $launcher; if (-not $p) { continue } }
        if (-not $started -and (Test-Path $log) -and (Get-Content $log | Select-String 'app.started').Count -gt $before) {
            $started = $clock.Elapsed.TotalSeconds
        }
        $p.Refresh()
        if (-not $window -and $p.MainWindowHandle -ne [IntPtr]::Zero) { $window = $clock.Elapsed.TotalSeconds }
    }
    if (-not $started) { Stop-Process -Id $launcher.Id; throw 'Eva did not start within 30 s' }
    [pscustomobject]@{ Process = $p; Launcher = $launcher; Started = $started; Window = $window }
}

function Stop-Eva($run) {
    Stop-Process -Id $run.Process.Id
    $run.Process.WaitForExit()
    $run.Launcher.WaitForExit(5000) | Out-Null
}

function Measure-Idle($p, [string]$State) {
    Start-Sleep -Seconds $Settle
    $p.Refresh()
    $cpu0 = $p.TotalProcessorTime.TotalMilliseconds
    $clock = [Diagnostics.Stopwatch]::StartNew()
    Start-Sleep -Seconds $Seconds
    $p.Refresh()
    $cpu = $p.TotalProcessorTime.TotalMilliseconds - $cpu0
    $wall = $clock.Elapsed.TotalMilliseconds
    [pscustomobject]@{
        State            = $State
        'CPU ms'         = [math]::Round($cpu)
        'Over s'         = [math]::Round($wall / 1000, 1)
        '% of one core'  = [math]::Round(100 * $cpu / $wall, 3)
        "% of all $cores" = [math]::Round(100 * $cpu / $wall / $cores, 4)
        'Working set MB' = [math]::Round($p.WorkingSet64 / 1MB, 1)
        'Private MB'     = [math]::Round($p.PrivateMemorySize64 / 1MB, 1)
    }
}

try {
    $run = Start-Eva 'demo' @('--demo')
    Write-Host ("start-up: app.started after {0:N2} s, window shown after {1:N2} s" -f $run.Started, $run.Window)
    $rows += Measure-Idle $run.Process 'Window visible'
    [Eva.Win]::ShowWindow($run.Process.MainWindowHandle, 6) | Out-Null  # SW_MINIMIZE
    $rows += Measure-Idle $run.Process 'Window minimised'
    Stop-Eva $run

    $tray = Start-Eva 'demo' @('--demo', '--minimized')
    Write-Host ("tray start-up: app.started after {0:N2} s" -f $tray.Started)
    $rows += Measure-Idle $tray.Process 'Tray only (no window)'
    Stop-Eva $tray

    $locked = Start-Eva 'normal' @()
    Write-Host ("normal folder: app.started after {0:N2} s, window shown after {1:N2} s" -f $locked.Started, $locked.Window)
    $rows += Measure-Idle $locked.Process 'Normal folder, locked'
    Stop-Eva $locked
} finally {
    Remove-Item Env:EVA_DATA_DIR, Env:PYTHONPATH -ErrorAction SilentlyContinue
}
$rows | Format-Table -AutoSize | Out-String -Width 200 | Write-Host
Write-Host "Method: process CPU time (TotalProcessorTime) over $Seconds s after $Settle s to settle; one core = 100 %; all cores = 100 % across $cores logical processors."
