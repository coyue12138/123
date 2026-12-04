param([switch]$Test)
$ErrorActionPreference = 'Continue'
. C:\Users\root\Tools\PowerLog.ps1
$BenchApp  = 'D:\project\python\Python3116\Scripts\benchmark_app.exe'
$ModelRoot = 'D:\project\Pythonproject\anomalib\model'
$base      = 'D:\project\Pythonproject\anomalib\fix_core'
$Py        = 'D:\project\python\Python3116\python.exe'
New-Item -ItemType Directory -Path $base -Force | Out-Null

$runs = New-Object System.Collections.Generic.List[object]
if ($Test) {
    $baseDir = Join-Path $base '_selftest'
    $runs.Add([pscustomobject]@{ Set='unlocked'; Cores='c1';  Batch='b1'; Model='Patchcore';  Prec='fp32'; Hint='latency';    Niter=10 })
    $runs.Add([pscustomobject]@{ Set='unlocked'; Cores='c16'; Batch='b1'; Model='EfficientAd'; Prec='int8'; Hint='throughput'; Niter=10 })
} else {
    $baseDir = $base
    foreach ($set in @('locked', 'unlocked')) {
        foreach ($cores in @('c1', 'c16')) {
            foreach ($batch in @('b1', 'b8')) {
                foreach ($model in @('Patchcore', 'EfficientAd')) {
                    foreach ($prec in @('fp32', 'fp16', 'int8')) {
                        foreach ($hint in @('latency', 'throughput')) {
                            $niter = if ($cores -eq 'c1' -and $batch -eq 'b8' -and $prec -in @('fp32', 'fp16')) { 40 } else { 80 }
                            $runs.Add([pscustomobject]@{ Set=$set; Cores=$cores; Batch=$batch; Model=$model; Prec=$prec; Hint=$hint; Niter=$niter })
                        }
                    }
                }
            }
        }
    }
}
New-Item -ItemType Directory -Path $baseDir -Force | Out-Null
if (!$Test) { Start-Transcript -Path (Join-Path $baseDir 'run_console.log') -Append | Out-Null }

$index = Join-Path $baseDir 'runs_index.csv'
if (!(Test-Path $index)) {
    "set,cores,batch,model,prec,hint,niter,command,affinity,start,end,status" | Out-File $index -Encoding utf8
}

$done = 0
$total = $runs.Count
foreach ($r in $runs) {
    $stem   = "{0}_{1}_{2}_cpu_{3}_{4}" -f $r.Model, $r.Prec, $r.Batch, $r.Cores, $r.Hint
    $runDir = Join-Path $baseDir $r.Set
    New-Item -ItemType Directory -Path $runDir -Force | Out-Null
    $xml    = Join-Path $ModelRoot "$($r.Model)\$($r.Prec)\model.xml"
    if ($r.Batch -eq 'b1') { $xml = Join-Path $ModelRoot "$($r.Model)\$($r.Prec)\batch1\model.xml" }
    else                   { $xml = Join-Path $ModelRoot "$($r.Model)\$($r.Prec)\batch8\model.xml" }
    $logPath = Join-Path $runDir "$stem.log"
    $powPath = Join-Path $runDir "$stem`_power.csv"
    $errPath = Join-Path $runDir "$stem`_stderr.log"
    $done++
    "$done/$total" | Out-File (Join-Path $baseDir 'progress.txt') -Encoding utf8

    if ((Test-Path $logPath) -and ((Get-Content $logPath -Raw) -match 'Throughput:')) {
        "resumed_skip $stem" | Write-Host
        continue
    }
    if (!(Test-Path $xml)) {
        "$($r.Set),$($r.Cores),$($r.Batch),$($r.Model),$($r.Prec),$($r.Hint),$($r.Niter),missing_model,,$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss'),,no_xml" |
            Out-File $index -Append -Encoding utf8
        continue
    }

    $bArgs = @('-m', $xml, '-d', 'CPU')
    if ($r.Set -eq 'locked') {
        $ip = if ($r.Prec -eq 'fp32') { 'f32' } else { 'f16' }
        $bArgs += @('-infer_precision', $ip)
    }
    $bArgs += @('-hint', $r.Hint, '-niter', "$($r.Niter)")

    $aff = if ($r.Cores -eq 'c1') { [IntPtr]1 } else { [IntPtr]0xFFFF }
    $startT = Get-Date -Format 'yyyy-MM-dd HH:mm:ss.fff'

    $job = Start-PowerLog -CsvPath $powPath -IntervalMs 500
    Start-Sleep -Milliseconds 800

    $status = 'done'
    $affSet = ''
    try {
        $cmdLine = "$BenchApp $($bArgs -join ' ') > `"$logPath`" 2> `"$errPath`""
        $p = Start-Process -FilePath 'cmd.exe' -ArgumentList @('/c', $cmdLine) -PassThru -WindowStyle Hidden
        try { $p.ProcessorAffinity = $aff; $affSet = $p.ProcessorAffinity } catch { $affSet = 'aff_fail' }
        if ($p.WaitForExit(1800000)) {
            if ($p.ExitCode -ne 0) { $status = "exit$($p.ExitCode)" }
        } else {
            $p.Kill(); $status = 'timeout'
        }
    } catch {
        $status = "spawn_fail:$($_.Exception.Message)"
    }

    Stop-Job $job -ErrorAction SilentlyContinue
    Remove-Job $job -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 500
    $endT = Get-Date -Format 'yyyy-MM-dd HH:mm:ss.fff'

    "$($r.Set),$($r.Cores),$($r.Batch),$($r.Model),$($r.Prec),$($r.Hint),$($r.Niter),`"$BenchApp $($bArgs -join ' ')`",$affSet,$startT,$endT,$status" |
        Out-File $index -Append -Encoding utf8
    "[$done/$total] $stem -> $status (affinity=$affSet)" | Write-Host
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

$summary = Join-Path $baseDir 'summary.csv'
"set,cores,batch,model,prec,hint,niter,throughput_fps,latency_ms,median_ms,cpu_avg_w,cpu_max_w,gpu_avg_w,gpu_max_w,status" |
    Out-File $summary -Encoding utf8

foreach ($r in $runs) {
    $stem    = "{0}_{1}_{2}_cpu_{3}_{4}" -f $r.Model, $r.Prec, $r.Batch, $r.Cores, $r.Hint
    $runDir  = Join-Path $baseDir $r.Set
    $logPath = Join-Path $runDir "$stem.log"
    $powPath = Join-Path $runDir "$stem`_power.csv"
    $mt = Get-Metrics $logPath
    if (!$mt[0]) { continue }
    $cAvg = ''; $cMax = ''; $gAvg = ''; $gMax = ''; $st = ''
    if (Test-Path $powPath) {
        $rows = Import-Csv $powPath
        $c = @($rows | Where-Object { $_.CpuPackageW -ne '' } | ForEach-Object { [double]$_.CpuPackageW })
        if ($c.Count -gt 0) {
            $cAvg = [math]::Round(($c | Measure-Object -Average).Average, 2)
            $cMax = [math]::Round(($c | Measure-Object -Maximum).Maximum, 2)
        }
        $g = @($rows | Where-Object { $_.GpuPowerW -ne '' } | ForEach-Object { [double]$_.GpuPowerW })
        if ($g.Count -gt 0) {
            $gAvg = [math]::Round(($g | Measure-Object -Average).Average, 2)
            $gMax = [math]::Round(($g | Measure-Object -Maximum).Maximum, 2)
        }
    }
    $idxRow = Import-Csv $index | Where-Object { $_.model -eq $r.Model -and $_.prec -eq $r.Prec -and $_.batch -eq $r.Batch -and $_.cores -eq $r.Cores -and $_.hint -eq $r.Hint -and $_.set -eq $r.Set } | Select-Object -First 1
    if ($idxRow) { $st = $idxRow.status }
    "{0},{1},{2},{3},{4},{5},{6},{7},{8},{9},{10},{11},{12},{13},{14}" -f `
        $r.Set, $r.Cores, $r.Batch, $r.Model, $r.Prec, $r.Hint, $r.Niter, $mt[0], $mt[1], $mt[2], $cAvg, $cMax, $gAvg, $gMax, $st |
        Out-File $summary -Append -Encoding utf8
}

$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
& $Py (Join-Path $PSScriptRoot 'gen_excel.py') $summary (Join-Path $baseDir "anomalib_fix_core_summary_$stamp.xlsx") $index
if ($LASTEXITCODE -ne 0) { "EXCEL_FAIL" | Write-Host }

if (!$Test) { "ALL_DONE" | Out-File (Join-Path $baseDir 'progress.txt') -Encoding utf8 }
