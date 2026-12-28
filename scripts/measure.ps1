# Measure Eva's start-up time, memory and idle CPU, over one or more runs. Each run starts three
# throwaway Evas at the same time: a demo with its window open (measured, then minimised and
# measured again), a demo in the tray, and a normal folder as it starts: locked. The owner there
# is a software key that Windows does not know, so no Windows Hello prompt can appear.
#   powershell -ExecutionPolicy Bypass -File scripts\measure.ps1 -DataDir C:\path\to\empty-folder [-Seconds 60] [-Runs 10]
# Eva runs for real (DPAPI key, Qt's windows platform) against a throwaway data folder, which
# must be empty or missing and must not be Eva's real data folder. Only the processes this script
# starts are stopped. CPU is reported as a share of one core and of the whole machine, and read
# every second; Windows counts it in steps of about 16 ms, so a peak second of 1.6 % is one step.
# Warm-up (each Eva from its launch until $Settle seconds after it was ready) is reported apart.
# "Front s" counts the seconds in which this Eva's window was the active one: the open demo is
# started last, so normally it is. "Used s" counts those in which the mouse or keyboard was used
# anywhere on the PC (only when, never what), "Changed s" those in which the window was not as it
# was left (opened from the tray, restored, minimised): someone using Eva is not idle time.
param([Parameter(Mandatory)][string]$DataDir, [int]$Seconds = 60, [int]$Settle = 10, [int]$Runs = 1)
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
[DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hWnd);
[DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
[StructLayout(LayoutKind.Sequential)] public struct LastInput { public uint Size; public uint Tick; }
[DllImport("user32.dll")] public static extern bool GetLastInputInfo(ref LastInput info);
public static uint Input() { LastInput i = new LastInput(); i.Size = 8; GetLastInputInfo(ref i); return i.Tick; }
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
for name in ("demo", "tray", "normal"):
    layout = ensure_layout(Path(sys.argv[1]) / name)
    keyring = KeyRing.load_or_create(layout.keys, DpapiKeyProtector())
    store = open_store(layout.database, keyring, backup_dir=layout.backups, demo=name != "normal")
    core = EvaCore.create(store, SystemClock(), keyring.audit_mac, "UTC")
    if name == "normal":
        enrol(core)
    core.settings.set("ui.onboarded", True)
    core.settings.set("sound.on", False)  # three start-up sounds at once would only annoy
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
    if (-not $started) {
        if ($p) { Stop-Process -Id $p.Id }  # Eva itself; its launcher ends with it
        else { Stop-Process -Id $launcher.Id }
        throw 'Eva did not start within 30 s'
    }
    [pscustomobject]@{ Process = $p; Launcher = $launcher; Started = $started; Window = $window; Clock = $clock }
}

function Stop-Eva($run) {
    Stop-Process -Id $run.Process.Id
    $run.Process.WaitForExit()
    $run.Launcher.WaitForExit(5000) | Out-Null
}

function Measure-Idle($cases, [int]$Run) {
    # $cases: State, Eva (what Start-Eva returned), Shown ('open', 'minimised' or 'none')
    foreach ($c in $cases) {
        $c.Eva.Process.Refresh()
        $c.First = $c.Last = $c.Eva.Process.TotalProcessorTime.TotalMilliseconds
        $c.Peak = 0.0; $c.Changed = 0; $c.Front = 0
    }
    $clock = [Diagnostics.Stopwatch]::StartNew()
    $before = 0.0; $used = 0; $seen = [Eva.Win]::Input()
    for ($i = 1; $i -le $Seconds; $i++) {
        $wait = $i * 1000 - $clock.Elapsed.TotalMilliseconds
        if ($wait -gt 0) { Start-Sleep -Milliseconds $wait }
        $now = $clock.Elapsed.TotalMilliseconds
        $touched = [Eva.Win]::Input()
        if ($touched -ne $seen) { $used++; $seen = $touched }
        $front = [Eva.Win]::GetForegroundWindow()
        foreach ($c in $cases) {
            $c.Eva.Process.Refresh()
            $cpu = $c.Eva.Process.TotalProcessorTime.TotalMilliseconds
            $c.Peak = [math]::Max($c.Peak, 100 * ($cpu - $c.Last) / ($now - $before))
            $c.Last = $cpu
            $window = $c.Eva.Process.MainWindowHandle
            $shown = if ($window -eq [IntPtr]::Zero) { 'none' }
                elseif ([Eva.Win]::IsIconic($window)) { 'minimised' } else { 'open' }
            if ($shown -ne $c.Shown) { $c.Changed++ }
            if ($shown -eq 'open' -and $front -eq $window) { $c.Front++ }
        }
        $before = $now
    }
    $wall = $clock.Elapsed.TotalMilliseconds
    foreach ($c in $cases) {
        $cpu = $c.Last - $c.First
        [pscustomobject]@{
            Run              = $Run
            State            = $c.State
            'CPU ms'         = [math]::Round($cpu)
            '% of one core'  = [math]::Round(100 * $cpu / $wall, 3)
            "% of all $cores" = [math]::Round(100 * $cpu / $wall / $cores, 4)
            'Peak second %'  = [math]::Round($c.Peak, 1)
            'Used s'         = $used
            'Changed s'      = $c.Changed
            'Front s'        = $c.Front
            'Working set MB' = [math]::Round($c.Eva.Process.WorkingSet64 / 1MB, 1)
            'Private MB'     = [math]::Round($c.Eva.Process.PrivateMemorySize64 / 1MB, 1)
        }
    }
}

function New-Case([string]$State, $Eva, [string]$Shown) {
    @{ State = $State; Eva = $Eva; Shown = $Shown }
}

function Get-Median($values) {
    $sorted = @($values | Sort-Object)
    $n = $sorted.Count
    if ($n % 2) { $sorted[($n - 1) / 2] } else { ($sorted[$n / 2 - 1] + $sorted[$n / 2]) / 2 }
}

$starts = @()
try {
    for ($run = 1; $run -le $Runs; $run++) {
        $evas = @()
        try {
            $locked = Start-Eva 'normal' @(); $evas += $locked
            $tray = Start-Eva 'tray' @('--demo', '--minimized'); $evas += $tray
            $open = Start-Eva 'demo' @('--demo'); $evas += $open
            foreach ($e in @(@('locked', $locked), @('tray', $tray), @('window', $open))) {
                $wait = $e[1].Started + $Settle - $e[1].Clock.Elapsed.TotalSeconds
                if ($wait -gt 0) { Start-Sleep -Milliseconds (1000 * $wait) }
                $e[1].Process.Refresh()
                $starts += [pscustomobject]@{
                    Run = $run; Start = $e[0]; 'Ready s' = [math]::Round($e[1].Started, 2)
                    'Window s' = if ($e[1].Window) { [math]::Round($e[1].Window, 2) } else { $null }
                    'Warm-up CPU ms' = [math]::Round($e[1].Process.TotalProcessorTime.TotalMilliseconds)
                }
            }
            $rows += Measure-Idle @((New-Case 'Window visible' $open 'open'), (New-Case 'Tray only' $tray 'none'),
                (New-Case 'Normal folder, locked' $locked 'open')) $run
            [Eva.Win]::ShowWindow($open.Process.MainWindowHandle, 6) | Out-Null  # SW_MINIMIZE
            Start-Sleep -Seconds $Settle
            $rows += Measure-Idle @((New-Case 'Window minimised' $open 'minimised'),
                (New-Case 'Tray only, later' $tray 'none'), (New-Case 'Locked, later' $locked 'open')) $run
        } finally {
            $evas | ForEach-Object { Stop-Eva $_ }
        }
    }
} finally {
    Remove-Item Env:EVA_DATA_DIR, Env:PYTHONPATH -ErrorAction SilentlyContinue
}
$rows | Sort-Object State, Run | Format-Table -AutoSize | Out-String -Width 220 | Write-Host
$one, $all = '% of one core', "% of all $cores"
$rows | Group-Object State | ForEach-Object {
    [pscustomobject]@{
        State                = $_.Name
        Runs                 = $_.Count
        'Median % one core'  = [math]::Round((Get-Median $_.Group.$one), 3)
        'Max % one core'     = ($_.Group.$one | Measure-Object -Maximum).Maximum
        "Max % all $cores"   = ($_.Group.$all | Measure-Object -Maximum).Maximum
        'Median peak second' = [math]::Round((Get-Median $_.Group.'Peak second %'), 1)
        'Runs over 1 %'      = @($_.Group.$one | Where-Object { $_ -ge 1 }).Count
        'Max memory MB'      = ($_.Group.'Working set MB' | Measure-Object -Maximum).Maximum
    }
} | Format-Table -AutoSize | Out-String -Width 220 | Write-Host
$starts | Group-Object Start | ForEach-Object {
    [pscustomobject]@{
        Start = $_.Name; Runs = $_.Count
        'Median ready s' = [math]::Round((Get-Median $_.Group.'Ready s'), 2)
        'Max ready s' = ($_.Group.'Ready s' | Measure-Object -Maximum).Maximum
        'Max window s' = ($_.Group.'Window s' | Measure-Object -Maximum).Maximum
        'Median warm-up CPU ms' = [math]::Round((Get-Median $_.Group.'Warm-up CPU ms'))
        'Max warm-up CPU ms' = ($_.Group.'Warm-up CPU ms' | Measure-Object -Maximum).Maximum
    }
} | Format-Table -AutoSize | Out-String -Width 220 | Write-Host
Write-Host "Method: process CPU time (TotalProcessorTime), read every second for $Seconds s, after $Settle s to settle (warm-up, reported apart); one core = 100 %; all cores = 100 % across $cores logical processors."
