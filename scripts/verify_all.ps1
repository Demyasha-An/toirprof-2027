#requires -Version 5.1
<#
.SYNOPSIS
    Full acceptance run for TOiR-Prof 2027.
.DESCRIPTION
    Checks DB (54/54), API tests, Desktop tests, Web build, diagrams.
    Usage: powershell -ExecutionPolicy Bypass -File scripts/verify_all.ps1
#>
[CmdletBinding()]
param(
    [switch]$SkipDb,
    [switch]$SkipWeb
)

$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
$results = New-Object System.Collections.Generic.List[object]

function Add-Result([string]$Name, [bool]$Ok, [string]$Detail) {
    $results.Add([pscustomobject]@{ Check = $Name; Status = $(if ($Ok) { 'PASS' } else { 'FAIL' }); Detail = $Detail })
    $color = if ($Ok) { 'Green' } else { 'Red' }
    Write-Host ("[{0}] {1} - {2}" -f $(if ($Ok) { 'PASS' } else { 'FAIL' }), $Name, $Detail) -ForegroundColor $color
}

# --- 1. Database ---
if (-not $SkipDb) {
    $state = docker inspect --format '{{.State.Health.Status}}' toirprof-postgres 2>$null
    if ($state -ne 'healthy') {
        Add-Result 'DB container' $false "state=$state (run: docker desktop start; docker compose up -d)"
    }
    else {
        $out = docker exec toirprof-postgres psql -U toirprof -d toirprof -q -f /sql/05_verify.sql 2>&1
        $ok = ($out -join "`n") -match 'все проверки пройдены'
        $fails = (($out | Select-String -Pattern '\| FAIL \|' | Where-Object { $_.Line -notmatch 'Блок' }) | Measure-Object).Count
        Add-Result 'DB verify 54/54' ($ok -and $fails -eq 0) "exit=$LASTEXITCODE, fails=$fails"
    }
}
else { Add-Result 'DB verify' $true 'skipped' }

# --- 2. API tests ---
$apiPy = Join-Path $root 'api\.venv\Scripts\python.exe'
$apiDir = Join-Path $root 'api'
if (Test-Path $apiPy) {
    Push-Location $apiDir
    try {
        $out = & $apiPy -m pytest -q 2>&1
        $code = $LASTEXITCODE
        $line = ($out | Select-Object -Last 1)
        Add-Result 'API pytest' ($code -eq 0) "$line (exit=$code)"
    }
    finally { Pop-Location }
}
else { Add-Result 'API pytest' $false 'api/.venv not found' }

# --- 3. Desktop tests ---
$deskPy = Join-Path $root 'desktop\.venv\Scripts\python.exe'
$deskDir = Join-Path $root 'desktop'
if (Test-Path $deskPy) {
    Push-Location $deskDir
    try {
        $out = & $deskPy -m pytest -q 2>&1
        $code = $LASTEXITCODE
        $line = ($out | Select-Object -Last 1)
        Add-Result 'Desktop pytest' ($code -eq 0) "$line (exit=$code)"
    }
    finally { Pop-Location }
}
else { Add-Result 'Desktop pytest' $false 'desktop/.venv not found' }

# --- 4. Web build ---
if (-not $SkipWeb) {
    $webDir = Join-Path $root 'web'
    if ((Test-Path $webDir) -and (Test-Path (Join-Path $webDir 'package.json'))) {
        Push-Location $webDir
        try {
            if (-not (Test-Path 'node_modules')) { npm install --silent 2>&1 | Out-Null }
            $out = npm run build 2>&1
            $code = $LASTEXITCODE
            Add-Result 'Web build' ($code -eq 0) "exit=$code"
        }
        finally { Pop-Location }
    }
    else { Add-Result 'Web build' $false 'web/ not found' }
}
else { Add-Result 'Web build' $true 'skipped' }

# --- 5. Diagrams ---
$check = Join-Path $root 'scripts\check_diagrams.py'
if (Test-Path $check) {
    $out = & python $check 2>&1
    $code = $LASTEXITCODE
    Add-Result 'Diagrams' ($code -eq 0) ($out | Select-Object -Last 1)
}
else { Add-Result 'Diagrams' $false 'check_diagrams.py not found' }

# --- Summary ---
Write-Host ""
$results | Format-Table -AutoSize
$failed = ($results | Where-Object { $_.Status -eq 'FAIL' }).Count
if ($failed -gt 0) {
    Write-Host "FAILED: $failed check(s)" -ForegroundColor Red
    exit 1
}
Write-Host "ALL CHECKS PASSED" -ForegroundColor Green
exit 0
