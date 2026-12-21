param(
    [string]$Root = ".",
    [string]$Manifest = "MANIFEST_SHA256.txt"
)

$manifestPath = Join-Path $Root $Manifest
if (-not (Test-Path $manifestPath)) { Write-Host "manifest not found: $manifestPath"; exit 1 }

$lines = Get-Content $manifestPath
$pass = 0; $fail = 0; $missing = 0

foreach ($line in $lines) {
    if (-not $line.Trim()) { continue }
    $parts = $line -split '  ', 2
    if ($parts.Count -ne 2) { continue }
    $expected = $parts[0].ToUpper()
    $rel = $parts[1].Trim()
    $full = Join-Path $Root $rel

    if (-not (Test-Path $full)) {
        Write-Host "MISSING  $rel"
        $missing++
        continue
    }
    $actual = (Get-FileHash $full -Algorithm SHA256).Hash
    if ($actual -eq $expected) {
        $pass++
    } else {
        Write-Host "MISMATCH $rel"
        Write-Host "  expect $expected"
        Write-Host "  actual $actual"
        $fail++
    }
}

Write-Host ""
Write-Host "total: $($lines.Count)  pass: $pass  mismatch: $fail  missing: $missing"
if ($fail -eq 0 -and $missing -eq 0) { Write-Host "ALL FILES IDENTICAL" ; exit 0 } else { exit 2 }
