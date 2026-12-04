$ErrorActionPreference = 'Continue'
. C:\Users\root\Tools\PowerLog.ps1
$BenchApp  = 'D:\project\python\Python3116\Scripts\benchmark_app.exe'
$ModelRoot = 'D:\project\Pythonproject\anomalib\model'
$base      = 'D:\project\Pythonproject\anomalib\fix_core\fast'
$Py        = 'D:\project\python\Python3116\python.exe'
New-Item -ItemType Directory -Path $base -Force | Out-Null

$fastList = Import-Csv 'D:\project\Pythonproject\anomalib\fix_core\fast_configs.csv'
$runs = New-Object System.Collections.Generic.List[object]
foreach ($row in $fastList) {
    $p = $row.cfg -split '_'
    foreach ($set in @('locked', 'unlocked')) {
        $runs.Add([pscustomobject]@{ Set=$set; Model=$p[0]; Prec=$p[1]; Batch=$p[2]; Cores=$p[3]; Hint=$p[4] })
    }
}

$index = Join-Path $base 'runs_index.csv'
"set,cores,batch,model,prec,hint,command,affinity,start,end,status" | Out-File $index -Encoding utf8

$i = 0; $total = $runs.Count
foreach ($r in $runs) {
    $i++
    $stem   = "{0}_{1}_{2}_cpu_{3}_{4}" -f $r.Model, $r.Prec, $r.Batch, $r.Cores, $r.Hint
    $runDir = Join-Path $base $r.Set
    New-Item -ItemType Directory -Path $runDir -Force | Out-Null
    if ($r.Batch -eq 'b1') { $xml = Join-Path $ModelRoot "$($r.Model)\$($r.Prec)\batch1\model.xml" }
    else                   { $xml = Join-Path $ModelRoot "$($r.Model)\$($r.Prec)\batch8\model.xml" }
    $logPath = Join-Path $runDir "$stem.log"
    $powPath = Join-Path $runDir "$stem`_power.csv"
    $errPath = Join-Path $runDir "$stem`_stderr.log"
    "$i/$total" | Out-File (Join-Path $base 'progress.txt') -Encoding utf8

    $bArgs = @('-m', $xml, '-d', 'CPU')
    if ($r.Set -eq 'locked') {
        $ip = if ($r.Prec -eq 'fp32') { 'f32' } else { 'f16' }
        $bArgs += @('-infer_precision', $ip)
    }
    $bArgs += @('-hint', $r.Hint, '-t', '15')

    $aff = if ($r.Cores -eq 'c1') { [IntPtr]1 } else { [IntPtr]0xFFFF }
    $startT = Get-Date -Format 'yyyy-MM-dd HH:mm:ss.fff'

    $job = Start-PowerLog -CsvPath $powPath -IntervalMs 500
    Start-Sleep -Milliseconds 800

    $status = 'done'; $affSet = ''
    try {
        $cmdLine = "$BenchApp $($bArgs -join ' ') > `"$logPath`" 2> `"$errPath`""
        $p = Start-Process -FilePath 'cmd.exe' -ArgumentList @('/c', $cmdLine) -PassThru -WindowStyle Hidden
        try { $p.ProcessorAffinity = $aff; $affSet = $p.ProcessorAffinity } catch { $affSet = 'aff_fail' }
        if ($p.WaitForExit(120000)) {
            if ($p.ExitCode -ne 0) { $status = "exit$($p.ExitCode)" }
        } else { $p.Kill(); $status = 'timeout' }
    } catch { $status = "spawn_fail:$($_.Exception.Message)" }

    Stop-Job $job -ErrorAction SilentlyContinue
    Remove-Job $job -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 500
    $endT = Get-Date -Format 'yyyy-MM-dd HH:mm:ss.fff'

    "$($r.Set),$($r.Cores),$($r.Batch),$($r.Model),$($r.Prec),$($r.Hint),`"$BenchApp $($bArgs -join ' ')`",$affSet,$startT,$endT,$status" |
        Out-File $index -Append -Encoding utf8
    "[$i/$total] $stem -> $status (affinity=$affSet)" | Write-Host
}

function Get-Metrics($logPath) {
    $t = ''; $l = ''; $m = ''
    if (Test-Path $logPath) {
        $txt = Get-Content $logPath -Raw -ErrorAction SilentlyContinue
        if ($txt -match 'Throughput:\s*([\d\.]+)') { $t = $Matches[1] }
        if ($txt -match 'Latency:\s*([\d\.]+)')    { $l = $Matches[1] }
        if ($txt -match 'Median:\s*([\d\.]+)')     { $m = $Matches[1] }
    }
    @($t, $l, $m)
}

$summary = Join-Path $base 'summary_fast.csv'
"set,cores,batch,model,prec,hint,mode,throughput_fps,latency_ms,median_ms,cpu_avg_w,cpu_max_w,status" |
    Out-File $summary -Encoding utf8

foreach ($r in $runs) {
    $stem   = "{0}_{1}_{2}_cpu_{3}_{4}" -f $r.Model, $r.Prec, $r.Batch, $r.Cores, $r.Hint
    $runDir = Join-Path $base $r.Set
    $logPath = Join-Path $runDir "$stem.log"
    $powPath = Join-Path $runDir "$stem`_power.csv"
    $mt = Get-Metrics $logPath
    if (!$mt[0]) { continue }
    $cAvg = ''; $cMax = ''
    if (Test-Path $powPath) {
        $rows = Import-Csv $powPath
        $c = @($rows | Where-Object { $_.CpuPackageW -ne '' } | ForEach-Object { [double]$_.CpuPackageW })
        if ($c.Count -gt 0) {
            $cAvg = [math]::Round(($c | Measure-Object -Average).Average, 2)
            $cMax = [math]::Round(($c | Measure-Object -Maximum).Maximum, 2)
        }
    }
    "{0},{1},{2},{3},{4},{5},{6},{7},{8},{9},{10},{11}" -f `
        $r.Set, $r.Cores, $r.Batch, $r.Model, $r.Prec, $r.Hint, 't15', $mt[0], $mt[1], $mt[2], $cAvg, $cMax, 'done' |
        Out-File $summary -Append -Encoding utf8
}

$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
& $Py (Join-Path $PSScriptRoot 'gen_excel.py') $summary (Join-Path $base "fast_summary_$stamp.xlsx") $index
"FAST_DONE" | Out-File (Join-Path $base 'progress.txt') -Encoding utf8
