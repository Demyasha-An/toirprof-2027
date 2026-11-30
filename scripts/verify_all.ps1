#requires -Version 5.1
<#
.SYNOPSIS
    Приёмочный прогон ТОиР-Проф (БД, API, Desktop, Web, диаграммы).

.DESCRIPTION
    Каждая проверка получает один из статусов:

        PASS     — выполнена и успешна;
        FAIL     — выполнена и провалена;
        NOT RUN  — не выполнена (пропущена флагом, нет окружения или каталога).

    NOT RUN никогда не считается успехом: итоговый exit code = 0 только если
    ВСЕ проверки в статусе PASS. Для каждой внешней команды проверяется
    $LASTEXITCODE, а не только текст вывода.

.PARAMETER SkipDb
    Пропустить проверки БД (статус NOT RUN, итог — ошибка).

.PARAMETER SkipApi
    Пропустить тесты API.

.PARAMETER SkipDesktop
    Пропустить тесты Desktop.

.PARAMETER SkipWeb
    Пропустить сборку Web.

.PARAMETER ContainerName
    Контейнер PostgreSQL для проверки (по умолчанию toirprof-postgres).
    Позволяет проверить изолированную БД, не трогая основной том.

.PARAMETER ApiDatabaseUrl
    DSN для запуска тестов API. Обязателен, если API-тесты не пропущены:
    api/app/core/config.py берёт DATABASE_URL из окружения/.env, поэтому без явного
    значения pytest пошёл бы в рабочую БД. Переданное значение подставляется в
    переменную окружения DATABASE_URL только на время запуска pytest и затем
    восстанавливается; в вывод и в детали результата URL не попадает.
    Укажите изолированную БД, например:
    -ApiDatabaseUrl 'postgresql+psycopg://USER:PASSWORD@127.0.0.1:PORT/DB'

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts/verify_all.ps1

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts/verify_all.ps1 -ContainerName toirprof-selftest -SkipApi -SkipDesktop -SkipWeb

.NOTES
    Файл сохранён в UTF-8 с BOM: Windows PowerShell 5.1 иначе читает кириллицу
    как ANSI и не может разобрать скрипт.
#>
[CmdletBinding()]
param(
    [switch]$SkipDb,
    [switch]$SkipApi,
    [switch]$SkipDesktop,
    [switch]$SkipWeb,
    [string]$ContainerName = 'toirprof-postgres',
    [string]$DbUser = 'toirprof',
    [string]$DbName = 'toirprof',
    [string]$ApiDatabaseUrl = ''
)

$ErrorActionPreference = 'Continue'

$root    = Split-Path -Parent $PSScriptRoot
$results = New-Object 'System.Collections.Generic.List[object]'

function Add-Result([string]$Name, [string]$Status, [string]$Detail) {
    $results.Add([pscustomobject]@{ Check = $Name; Status = $Status; Detail = $Detail })
    $color = 'Yellow'
    if ($Status -eq 'PASS') { $color = 'Green' }
    elseif ($Status -eq 'FAIL') { $color = 'Red' }
    Write-Host ("[{0,-7}] {1} - {2}" -f $Status, $Name, $Detail) -ForegroundColor $color
}

function Test-DockerDaemon {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { return $false }
    & docker info --format '{{.ServerVersion}}' 2>$null | Out-Null
    return ($LASTEXITCODE -eq 0)
}

# --- 1. Database container ---------------------------------------------------
$dbReady = $false
if ($SkipDb) {
    Add-Result 'DB container' 'NOT RUN' 'skipped via -SkipDb'
}
elseif (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Add-Result 'DB container' 'NOT RUN' 'docker not found in PATH'
}
elseif (-not (Test-DockerDaemon)) {
    Add-Result 'DB container' 'NOT RUN' 'docker daemon unavailable (docker desktop start)'
}
else {
    $state = ((& docker inspect --format '{{.State.Health.Status}}' $ContainerName 2>$null) -join "`n").Trim()
    $inspectCode = $LASTEXITCODE
    if ($inspectCode -ne 0) {
        Add-Result 'DB container' 'FAIL' ("container '$ContainerName' not found (scripts/bootstrap.ps1)")
    }
    elseif ($state -ne 'healthy') {
        Add-Result 'DB container' 'FAIL' "health=$state"
    }
    else {
        Add-Result 'DB container' 'PASS' "healthy ($ContainerName)"
        $dbReady = $true
    }
}

# --- 2. Database verify 05_verify.sql ---------------------------------------
if (-not $dbReady) {
    $reason = 'not run: database container is not available'
    if ($SkipDb) { $reason = 'skipped via -SkipDb' }
    Add-Result 'DB verify' 'NOT RUN' $reason
}
else {
    $out = & docker exec $ContainerName psql -X -q -t -v ON_ERROR_STOP=1 -U $DbUser -d $DbName -f '/sql/05_verify.sql' 2>&1
    $code = $LASTEXITCODE
    # -t (tuples only) убирает заголовки таблиц: иначе строка «Блок | PASS | FAIL | Всего»
    # даёт ложный FAIL. Формат строки данных: «блок | аспект | статус | детали»,
    # статус — ASCII PASS/FAIL.
    $pass = 0
    $fail = 0
    foreach ($line in $out) {
        $s = [string]$line
        if ($s.IndexOf('|') -lt 0) { continue }
        $parts = $s.Split('|')
        if ($parts.Count -lt 4) { continue }
        $status = $parts[2].Trim()
        if ($status -eq 'PASS') { $pass++ }
        elseif ($status -eq 'FAIL') { $fail++ }
    }
    $detail = "PASS=$pass FAIL=$fail exit=$code"
    if ($code -ne 0) {
        Add-Result 'DB verify' 'FAIL' "$detail (psql error, см. вывод 05_verify.sql)"
    }
    elseif ($pass -eq 0) {
        Add-Result 'DB verify' 'FAIL' "$detail (не удалось разобрать результат)"
    }
    elseif ($fail -gt 0) {
        Add-Result 'DB verify' 'FAIL' $detail
    }
    else {
        Add-Result 'DB verify' 'PASS' $detail
    }
}

# --- 3. API tests ------------------------------------------------------------
$apiDir = Join-Path $root 'api'
$apiPy  = Join-Path $apiDir '.venv\Scripts\python.exe'
if ($SkipApi) {
    Add-Result 'API pytest' 'NOT RUN' 'skipped via -SkipApi'
}
elseif (-not (Test-Path -LiteralPath (Join-Path $apiDir 'pyproject.toml'))) {
    Add-Result 'API pytest' 'NOT RUN' 'api/ отсутствует'
}
elseif (-not (Test-Path -LiteralPath $apiPy)) {
    Add-Result 'API pytest' 'NOT RUN' 'api/.venv отсутствует (scripts/bootstrap.ps1)'
}
elseif ([string]::IsNullOrWhiteSpace($ApiDatabaseUrl)) {
    # Без явного DSN pytest подхватил бы DATABASE_URL из .env и пошёл в рабочую БД.
    Add-Result 'API pytest' 'NOT RUN' ("нет -ApiDatabaseUrl: запуск отменён, чтобы не тронуть рабочую БД. " +
        "Пример: -ApiDatabaseUrl 'postgresql+psycopg://USER:PASSWORD@127.0.0.1:PORT/DB'")
}
else {
    Push-Location $apiDir
    $hadUrl = $null -ne $env:DATABASE_URL
    $prevUrl = $env:DATABASE_URL
    try {
        $env:DATABASE_URL = $ApiDatabaseUrl
        $out = & $apiPy -m pytest -q 2>&1
        $code = $LASTEXITCODE
        # Санитизация: в текст результата не должен попасть DSN с паролем.
        $line = [string](@($out) | Select-Object -Last 1)
        $line = $line -replace 'postgresql\+?[A-Za-z0-9_]*://\S+', '<dsn>'
        $line = $line -replace '(?i)(password=)\S+', '$1***'
        $detail = "DATABASE_URL supplied; $line (exit=$code)"
        if ($code -eq 0) { Add-Result 'API pytest' 'PASS' $detail }
        else { Add-Result 'API pytest' 'FAIL' $detail }
    }
    finally {
        if ($hadUrl) { $env:DATABASE_URL = $prevUrl }
        else { Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue }
        Pop-Location
    }
}

# --- 4. Desktop tests --------------------------------------------------------
$deskDir = Join-Path $root 'desktop'
$deskPy  = Join-Path $deskDir '.venv\Scripts\python.exe'
if ($SkipDesktop) {
    Add-Result 'Desktop pytest' 'NOT RUN' 'skipped via -SkipDesktop'
}
elseif (-not (Test-Path -LiteralPath $deskDir)) {
    Add-Result 'Desktop pytest' 'NOT RUN' 'desktop/ отсутствует'
}
elseif (-not (Test-Path -LiteralPath $deskPy)) {
    Add-Result 'Desktop pytest' 'NOT RUN' 'desktop/.venv отсутствует'
}
else {
    Push-Location $deskDir
    try {
        $out = & $deskPy -m pytest -q 2>&1
        $code = $LASTEXITCODE
        $line = (@($out) | Select-Object -Last 1)
        if ($code -eq 0) { Add-Result 'Desktop pytest' 'PASS' "$line (exit=$code)" }
        else { Add-Result 'Desktop pytest' 'FAIL' "$line (exit=$code)" }
    }
    finally { Pop-Location }
}

# --- 5. Web build ------------------------------------------------------------
$webDir = Join-Path $root 'web'
if ($SkipWeb) {
    Add-Result 'Web build' 'NOT RUN' 'skipped via -SkipWeb'
}
elseif (-not (Test-Path -LiteralPath (Join-Path $webDir 'package.json'))) {
    Add-Result 'Web build' 'NOT RUN' 'web/ отсутствует'
}
elseif (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Add-Result 'Web build' 'NOT RUN' 'npm not found in PATH'
}
else {
    Push-Location $webDir
    try {
        if (-not (Test-Path 'node_modules')) {
            $null = & npm ci --silent 2>&1
            if ($LASTEXITCODE -ne 0) { $null = & npm install --silent 2>&1 }
        }
        $installCode = $LASTEXITCODE
        if (-not (Test-Path 'node_modules')) {
            Add-Result 'Web build' 'FAIL' "npm ci/install exit=$installCode (node_modules отсутствует)"
        }
        else {
            $out = & npm run build 2>&1
            $code = $LASTEXITCODE
            $line = (@($out) | Select-Object -Last 1)
            if ($code -eq 0) { Add-Result 'Web build' 'PASS' "exit=$code" }
            else { Add-Result 'Web build' 'FAIL' "$line (exit=$code)" }
        }
    }
    finally { Pop-Location }
}

# --- 6. Diagrams -------------------------------------------------------------
$checkDiagrams = Join-Path $root 'scripts\check_diagrams.py'
if (-not (Test-Path -LiteralPath $checkDiagrams)) {
    Add-Result 'Diagrams' 'NOT RUN' 'scripts/check_diagrams.py отсутствует'
}
elseif (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Add-Result 'Diagrams' 'NOT RUN' 'python not found in PATH'
}
else {
    $out = & python $checkDiagrams 2>&1
    $code = $LASTEXITCODE
    $line = (@($out) | Select-Object -Last 1)
    if ($code -eq 0) { Add-Result 'Diagrams' 'PASS' "$line (exit=$code)" }
    else { Add-Result 'Diagrams' 'FAIL' "$line (exit=$code)" }
}

# --- Summary -----------------------------------------------------------------
Write-Host ""
$results | Format-Table -AutoSize

$passCount   = @($results | Where-Object { $_.Status -eq 'PASS' }).Count
$failCount   = @($results | Where-Object { $_.Status -eq 'FAIL' }).Count
$notRunCount = @($results | Where-Object { $_.Status -eq 'NOT RUN' }).Count

Write-Host ("Итого: PASS={0} FAIL={1} NOT RUN={2} (всего {3})" -f $passCount, $failCount, $notRunCount, $results.Count)

if ($notRunCount -gt 0) {
    Write-Host "Не выполнены (NOT RUN => не считается успехом):" -ForegroundColor Yellow
    $results | Where-Object { $_.Status -eq 'NOT RUN' } | ForEach-Object {
        Write-Host ("  - {0}: {1}" -f $_.Check, $_.Detail) -ForegroundColor Yellow
    }
}

if ($failCount -gt 0 -or $notRunCount -gt 0) {
    Write-Host ("ПРОВАЛЕНО: {0} FAIL, {1} NOT RUN" -f $failCount, $notRunCount) -ForegroundColor Red
    exit 1
}

Write-Host "ALL CHECKS PASSED" -ForegroundColor Green
exit 0
