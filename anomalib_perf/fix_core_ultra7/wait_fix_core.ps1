$ErrorActionPreference = 'Continue'
$Log = 'D:\project\Pythonproject\anomalib\fix_core\watchdog.log'
function Log($m) { "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $m" | Out-File $Log -Append -Encoding utf8 }

Log 'watchdog started, waiting for yolov10 (run_corelimit.py) to finish'
$clean = 0
while ($true) {
    $busy = Get-CimInstance Win32_Process |
        Where-Object { $_.CommandLine -match 'run_corelimit\.py|lhm_power\.py|benchmark_app' }
    if ($busy) { $clean = 0 } else { $clean++ }
    if ($clean -ge 2) { break }
    Start-Sleep -Seconds 60
}
Log 'yolov10 finished (no run_corelimit/lhm_power/benchmark_app process)'

while ($true) {
    try {
        Invoke-RestMethod -Uri 'http://localhost:8085/data.json' -TimeoutSec 5 | Out-Null
        Log 'LHM online, launching anomalib benchmark'
        break
    } catch {
        Log 'LHM(localhost:8085) offline, retry in 30s'
        Start-Sleep -Seconds 30
    }
}

$running = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'run_fix_core\.ps1' }
if ($running) {
    Log 'run_fix_core.ps1 already running, skip launch'
} else {
    Start-Process powershell -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','D:\project\Pythonproject\anomalib\fix_core\run_fix_core.ps1' -WindowStyle Hidden
    Log 'run_fix_core.ps1 launched (96 runs)'
}
