#requires -Version 5.1
<#
.SYNOPSIS
    Подготовка окружения ТОиР-Проф: БД, API, Web.

.DESCRIPTION
    Скрипт безопасный и повторяемый.

    * Корневой .env — единственный источник настроек. Он создаётся из .env.example,
      плейсхолдеры пароля/JWT заменяются случайными значениями только для новой БД.
    * db/.env синхронизируется с корневым .env (его читает API и `cd db; docker compose`).
    * docker compose всегда вызывается с --env-file <корень>/.env, поэтому пароль
      из корневого .env реально применяется к контейнеру.
    * Схема, функции, триггеры и seed применяются ТОЛЬКО к пустой базе.
      Повторный запуск на готовой базе ничего не пересоздаёт — выполняется лишь
      проверка 05_verify.sql (она работает в транзакции с ROLLBACK).
    * Том postgres_data никогда не удаляется, кроме явного -RecreateDb.

.PARAMETER InitDb
    Явная чистая инициализация. Требует пустую БД: если таблицы уже есть,
    скрипт завершится ошибкой, чтобы случайно не прогнать схему/seed повторно.

.PARAMETER VerifyDb
    Только проверка существующей базы (05_verify.sql). Ничего не создаёт и не меняет.

.PARAMETER RecreateDb
    ОПАСНО: `docker compose down -v` (том с данными удаляется), затем чистая
    инициализация. Требует явного указания флага.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts/bootstrap.ps1

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts/bootstrap.ps1 -VerifyDb

.NOTES
    Файл сохранён в UTF-8 с BOM: Windows PowerShell 5.1 иначе читает кириллицу
    как ANSI и не может разобрать скрипт.
#>
[CmdletBinding()]
param(
    [switch]$SkipDb,
    [switch]$SkipApi,
    [switch]$SkipWeb,
    [switch]$InitDb,
    [switch]$VerifyDb,
    [switch]$RecreateDb
)

$ErrorActionPreference = 'Continue'

$root          = Split-Path -Parent $PSScriptRoot
$envFile       = Join-Path $root '.env'
$envExample    = Join-Path $root '.env.example'
$dbDir         = Join-Path $root 'db'
$dbEnvFile     = Join-Path $dbDir '.env'
$composeFile   = Join-Path $dbDir 'compose.yaml'
$containerName = 'toirprof-postgres'
$utf8NoBom     = New-Object System.Text.UTF8Encoding($false)

function Write-Step([string]$Text) {
    Write-Host ""
    Write-Host "==> $Text" -ForegroundColor Cyan
}
function Write-Ok([string]$Text)   { Write-Host "    $Text" -ForegroundColor Green }
function Write-Note([string]$Text) { Write-Host "    $Text" -ForegroundColor DarkGray }
function Write-Warn([string]$Text) { Write-Host "    $Text" -ForegroundColor Yellow }
function Fail([string]$Text)       { throw $Text }

function New-RandomSecret([int]$ByteCount) {
    $buf = New-Object byte[] $ByteCount
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($buf) } finally { $rng.Dispose() }
    return ([Convert]::ToBase64String($buf)).TrimEnd('=') -replace '\+', '-' -replace '/', '_'
}

function Get-DotEnv([string]$Path) {
    $map = @{}
    if (-not (Test-Path -LiteralPath $Path)) { return $map }
    foreach ($line in [IO.File]::ReadAllLines($Path, [Text.Encoding]::UTF8)) {
        $t = $line.Trim()
        if ($t.Length -eq 0 -or $t.StartsWith('#')) { continue }
        $i = $t.IndexOf('=')
        if ($i -lt 1) { continue }
        $key = $t.Substring(0, $i).Trim().ToUpperInvariant()
        $value = $t.Substring($i + 1).Trim()
        if ($value.Length -ge 2 -and $value.StartsWith('"') -and $value.EndsWith('"')) {
            $value = $value.Substring(1, $value.Length - 2)
        }
        $map[$key] = $value
    }
    return $map
}

function Set-DotEnvValue([string]$Path, [hashtable]$Values) {
    $lines = New-Object 'System.Collections.Generic.List[string]'
    if (Test-Path -LiteralPath $Path) {
        foreach ($l in [IO.File]::ReadAllLines($Path, [Text.Encoding]::UTF8)) { $lines.Add($l) }
    }
    $remaining = @{}
    foreach ($k in $Values.Keys) { $remaining[$k] = $true }
    for ($i = 0; $i -lt $lines.Count; $i++) {
        $line = $lines[$i]
        $t = $line.Trim()
        if ($t.Length -eq 0 -or $t.StartsWith('#')) { continue }
        $eq = $t.IndexOf('=')
        if ($eq -lt 1) { continue }
        $key = $t.Substring(0, $eq).Trim().ToUpperInvariant()
        if ($Values.ContainsKey($key)) {
            $lines[$i] = ('{0}={1}' -f $key, $Values[$key])
            $remaining.Remove($key)
        }
    }
    foreach ($k in $Values.Keys) {
        if ($remaining.ContainsKey($k)) { $lines.Add(('{0}={1}' -f $k, $Values[$k])) }
    }
    $text = (($lines -join "`n").TrimEnd("`n")) + "`n"
    [IO.File]::WriteAllText($Path, $text, $utf8NoBom)
}

function Get-LiveContainerPassword([string]$Name) {
    $raw = & docker inspect --format '{{range .Config.Env}}{{println .}}{{end}}' $Name 2>$null
    if ($LASTEXITCODE -ne 0) { return $null }
    foreach ($line in $raw) {
        $s = [string]$line
        if ($s.StartsWith('POSTGRES_PASSWORD=')) { return $s.Substring('POSTGRES_PASSWORD='.Length) }
    }
    return $null
}

Write-Host "Проект: $root" -ForegroundColor Cyan

try {
    # ---------------------------------------------------------------- окружение
    Write-Step "Окружение (.env)"

    if (-not (Test-Path -LiteralPath $envExample)) {
        Fail "Не найден $envExample — без шаблона настроек продолжать нельзя."
    }
    if (-not (Test-Path -LiteralPath $envFile)) {
        Copy-Item -LiteralPath $envExample -Destination $envFile
        Write-Note "Создан .env из .env.example."
    }

    $cfg = Get-DotEnv $envFile

    $pw = [string]$cfg['POSTGRES_PASSWORD']
    $pwIsPlaceholder = ([string]::IsNullOrWhiteSpace($pw) -or $pw -like 'replace_with_*')
    $livePw = $null

    # Пароль читаем у существующего контейнера независимо от -SkipDb: иначе при
    # `bootstrap.ps1 -SkipDb` на машине с готовой базой .env получил бы другой пароль.
    if (Get-Command docker -ErrorAction SilentlyContinue) {
        & docker inspect --format '{{.Name}}' $containerName *> $null
        if ($LASTEXITCODE -eq 0) { $livePw = Get-LiveContainerPassword $containerName }
    }

    if ($pwIsPlaceholder) {
        if (-not [string]::IsNullOrWhiteSpace($livePw) -and $livePw -notlike 'replace_with_*') {
            # Контейнер уже создан с этим паролем: подхватываем его, иначе API перестанет подключаться.
            $pw = $livePw
            Set-DotEnvValue $envFile @{ 'POSTGRES_PASSWORD' = $pw }
            Write-Note "POSTGRES_PASSWORD взят из уже запущенного контейнера (значение не выводится)."
        }
        elseif (-not [string]::IsNullOrWhiteSpace($livePw)) {
            $pw = $livePw
            Set-DotEnvValue $envFile @{ 'POSTGRES_PASSWORD' = $pw }
            Write-Warn "Контейнер создан с паролем-заглушкой из .env.example. Смените пароль вручную (двумя файлами: .env и БД) или пересоздайте БД через -RecreateDb."
        }
        else {
            $pw = New-RandomSecret 24
            Set-DotEnvValue $envFile @{ 'POSTGRES_PASSWORD' = $pw }
            Write-Warn "Сгенерирован новый POSTGRES_PASSWORD (значение не выводится)."
        }
    }
    elseif (-not [string]::IsNullOrWhiteSpace($livePw) -and $livePw -ne $pw) {
        Write-Warn "Пароль в .env отличается от пароля контейнера $containerName — API может не подключиться."
        Write-Warn "Синхронизируйте вручную или пересоздайте БД через -RecreateDb."
    }

    $jwt = [string]$cfg['JWT_SECRET']
    if ([string]::IsNullOrWhiteSpace($jwt) -or $jwt -like 'replace_with_*') {
        $jwt = New-RandomSecret 48
        Set-DotEnvValue $envFile @{ 'JWT_SECRET' = $jwt }
        Write-Warn "Сгенерирован новый JWT_SECRET (значение не выводится)."
    }

    $cfg = Get-DotEnv $envFile
    $dbUser = [string]$cfg['POSTGRES_USER']; if ([string]::IsNullOrWhiteSpace($dbUser)) { $dbUser = 'toirprof' }
    $dbName = [string]$cfg['POSTGRES_DB'];   if ([string]::IsNullOrWhiteSpace($dbName)) { $dbName = 'toirprof' }
    $dbHost = [string]$cfg['POSTGRES_HOST']; if ([string]::IsNullOrWhiteSpace($dbHost)) { $dbHost = '127.0.0.1' }
    $dbPort = [string]$cfg['POSTGRES_PORT']; if ([string]::IsNullOrWhiteSpace($dbPort)) { $dbPort = '55433' }

    $dbUrl = [string]$cfg['DATABASE_URL']
    if ([string]::IsNullOrWhiteSpace($dbUrl) -or $dbUrl -like '*replace_with_*') {
        $dbUrl = ('postgresql+psycopg://{0}:{1}@{2}:{3}/{4}' -f [uri]::EscapeDataString($dbUser), [uri]::EscapeDataString($pw), $dbHost, $dbPort, $dbName)
        Set-DotEnvValue $envFile @{ 'DATABASE_URL' = $dbUrl }
        Write-Note "DATABASE_URL собран из POSTGRES_*."
    }
    elseif (($dbUrl -notlike "*$pw*") -and ($dbUrl -notlike "*$([uri]::EscapeDataString($pw))*")) {
        Write-Warn "DATABASE_URL не содержит текущий POSTGRES_PASSWORD — API может не подключиться."
    }

    # db/.env читается API и нужен для `cd db; docker compose ...` без --env-file.
    $dbCfg = Get-DotEnv $dbEnvFile
    $dbPw = [string]$dbCfg['POSTGRES_PASSWORD']
    if ([string]::IsNullOrWhiteSpace($dbPw) -or $dbPw -ne $pw) {
        $text = ("# Синхронизировано из корневого .env скриптом scripts/bootstrap.ps1.`n" +
                 "# Файл не коммитится (db/.gitignore). Меняйте пароль в корневом .env.`n" +
                 "POSTGRES_PASSWORD=$pw`n")
        [IO.File]::WriteAllText($dbEnvFile, $text, $utf8NoBom)
        Write-Note "db/.env синхронизирован с корневым .env."
    }

    Write-Ok ".env готов: $envFile"

    # ------------------------------------------------------------------ database
    if ($SkipDb) {
        Write-Step "База данных: пропущено (-SkipDb)"
        if ($VerifyDb) { Write-Warn "-VerifyDb игнорируется вместе с -SkipDb." }
    }
    else {
        Write-Step "База данных (PostgreSQL 17 в Docker)"

        if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
            Fail "Команда 'docker' не найдена в PATH. Установите Docker Desktop."
        }
        & docker info --format '{{.ServerVersion}}' 2>$null | Out-Null
        if ($LASTEXITCODE -ne 0) {
            Fail "Docker-демон недоступен. Запустите Docker Desktop: docker desktop start"
        }
        if (-not (Test-Path -LiteralPath $composeFile)) { Fail "Не найден $composeFile" }

        # Compose всегда получает корневой .env: иначе он прочитал бы db/.env.
        $composeArgs = @('compose', '--env-file', $envFile, '-f', $composeFile)

        if ($RecreateDb -and $VerifyDb) {
            Fail "Флаги -RecreateDb и -VerifyDb несовместимы."
        }

        if ($RecreateDb) {
            Write-Warn "ВНИМАНИЕ: удаляется том toirprof-postgres-data со всеми данными."
            & docker @composeArgs 'down' '-v' 2>&1 | ForEach-Object { Write-Note ([string]$_) }
            if ($LASTEXITCODE -ne 0) { Fail "docker compose down -v завершился с кодом $LASTEXITCODE." }
        }

        Write-Note "docker compose --env-file .env -f db/compose.yaml up -d"
        & docker @composeArgs 'up' '-d' 2>&1 | ForEach-Object { Write-Note ([string]$_) }
        if ($LASTEXITCODE -ne 0) { Fail "docker compose up завершился с кодом $LASTEXITCODE." }

        Write-Note "Ожидание готовности PostgreSQL..."
        $deadline = (Get-Date).AddMinutes(2)
        $state = ''
        $inspectCode = 1
        do {
            Start-Sleep -Seconds 2
            $state = ((& docker inspect --format '{{.State.Health.Status}}' $containerName 2>$null) -join "`n").Trim()
            $inspectCode = $LASTEXITCODE
        } while (($inspectCode -eq 0 -and $state -ne 'healthy') -and ((Get-Date) -lt $deadline))

        if ($inspectCode -ne 0) {
            Fail "Контейнер $containerName не найден. Проверьте: docker compose --env-file .env -f db/compose.yaml ps"
        }
        if ($state -ne 'healthy') { Fail "PostgreSQL не стал healthy за 2 минуты (state='$state')." }
        Write-Ok "PostgreSQL healthy."

        function Invoke-PsqlFile([string]$FileName) {
            & docker exec $containerName psql -X -q -v ON_ERROR_STOP=1 -U $dbUser -d $dbName -f "/sql/$FileName" 2>&1 |
                ForEach-Object { Write-Host "      $_" -ForegroundColor DarkGray }
            $code = $LASTEXITCODE
            if ($code -ne 0) { Fail "psql вернул $code при выполнении $FileName." }
            return $code
        }

        function Get-TableCount {
            $sql = "SELECT count(*) FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE';"
            $out = ((& docker exec $containerName psql -X -qtA -v ON_ERROR_STOP=1 -U $dbUser -d $dbName -c $sql 2>$null) -join "`n").Trim()
            if ($LASTEXITCODE -ne 0) { Fail "Не удалось прочитать список таблиц (exit=$LASTEXITCODE)." }
            $n = 0
            if ([int]::TryParse($out, [ref]$n)) { return $n }
            Fail "Неожиданный ответ при подсчёте таблиц: '$out'"
        }

        function Invoke-DbVerify {
            # -t (tuples only): без заголовков таблиц. Иначе строка заголовка
            # сводки «Блок | PASS | FAIL | Всего» считается провалом.
            $out = & docker exec $containerName psql -X -q -t -v ON_ERROR_STOP=1 -U $dbUser -d $dbName -f '/sql/05_verify.sql' 2>&1
            $code = $LASTEXITCODE
            $pass = 0
            $fail = 0
            foreach ($line in $out) {
                $s = ([string]$line)
                if ($s.IndexOf('|') -lt 0) { continue }
                $parts = $s.Split('|')
                if ($parts.Count -lt 4) { continue }
                $status = $parts[2].Trim()
                if ($status -eq 'PASS') { $pass++ }
                elseif ($status -eq 'FAIL') { $fail++ }
            }
            return @{ ExitCode = $code; Pass = $pass; Fail = $fail; Output = $out }
        }

        function Show-VerifyFailures($Rows) {
            $shown = 0
            foreach ($line in $Rows) {
                $s = [string]$line
                $p = $s.Split('|')
                if ($p.Count -ge 4 -and $p[2].Trim() -eq 'FAIL') {
                    Write-Host ("    FAIL: " + $s.Trim()) -ForegroundColor Red
                    $shown++
                }
            }
            if ($shown -eq 0) {
                Write-Host "    (строк FAIL в тексте нет — смотрите exit code и вывод psql)" -ForegroundColor Red
            }
        }

        $tableCount = Get-TableCount

        if ($VerifyDb) {
            Write-Step "Проверка существующей базы (05_verify.sql, без изменений)"
            $r = Invoke-DbVerify
            Write-Host ("    PASS={0} FAIL={1} exit={2}" -f $r.Pass, $r.Fail, $r.ExitCode)
            if ($r.ExitCode -ne 0) { Show-VerifyFailures $r.Output; Fail "05_verify.sql завершился с кодом $($r.ExitCode)." }
            if ($r.Pass -eq 0) { Show-VerifyFailures $r.Output; Fail "Не удалось разобрать результат проверки (PASS=0)." }
            if ($r.Fail -gt 0) { Show-VerifyFailures $r.Output; Fail "Провалено проверок: $($r.Fail)." }
            Write-Ok "Проверка пройдена: $($r.Pass)/$($r.Pass) PASS."
        }
        elseif ($tableCount -eq 0) {
            Write-Step "Чистая инициализация БД (база пуста)"
            foreach ($f in @('01_schema.sql', '02_functions.sql', '03_triggers.sql', '04_seed.sql')) {
                Write-Note "-> $f"
                $null = Invoke-PsqlFile $f
            }
            Write-Step "Проверка после инициализации"
            $r = Invoke-DbVerify
            Write-Host ("    PASS={0} FAIL={1} exit={2}" -f $r.Pass, $r.Fail, $r.ExitCode)
            if ($r.ExitCode -ne 0 -or $r.Fail -gt 0 -or $r.Pass -eq 0) {
                Show-VerifyFailures $r.Output
                Fail "Проверка БД не прошла: PASS=$($r.Pass) FAIL=$($r.Fail) exit=$($r.ExitCode)."
            }
            Write-Ok "БД инициализирована и проверена: $($r.Pass)/$($r.Pass) PASS."
        }
        else {
            $equipmentSql = "SELECT to_regclass('public.equipment') IS NOT NULL;"
            $equipment = ((& docker exec $containerName psql -X -qtA -v ON_ERROR_STOP=1 -U $dbUser -d $dbName -c $equipmentSql 2>$null) -join "`n").Trim()
            if ($equipment -ne 't') {
                Fail ("В базе $tableCount таблиц, но схемы ТОиР нет. Похоже на прерванную инициализацию: " +
                      "пересоздайте БД через -RecreateDb (удалит данные) или разберитесь вручную.")
            }
            if ($InitDb) {
                Fail ("База не пуста ($tableCount таблиц): схема и seed повторно не применяются. " +
                      "Для чистой инициализации используйте -RecreateDb, для проверки — -VerifyDb.")
            }
            Write-Note "База уже инициализирована ($tableCount таблиц) — схема/seed пропущены."
            Write-Step "Проверка существующей базы (05_verify.sql)"
            $r = Invoke-DbVerify
            Write-Host ("    PASS={0} FAIL={1} exit={2}" -f $r.Pass, $r.Fail, $r.ExitCode)
            if ($r.ExitCode -ne 0 -or $r.Fail -gt 0 -or $r.Pass -eq 0) {
                Show-VerifyFailures $r.Output
                Fail "Проверка БД не прошла: PASS=$($r.Pass) FAIL=$($r.Fail) exit=$($r.ExitCode)."
            }
            Write-Ok "Проверка пройдена: $($r.Pass)/$($r.Pass) PASS."
        }
    }

    # ----------------------------------------------------------------------- API
    $apiDir = Join-Path $root 'api'
    if ($SkipApi) {
        Write-Step "API: пропущено (-SkipApi)"
    }
    elseif (-not (Test-Path (Join-Path $apiDir 'pyproject.toml'))) {
        Write-Step "API: пропущено (нет api/pyproject.toml)"
    }
    else {
        Write-Step "API (venv + зависимости)"
        if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
            Fail "Команда 'python' не найдена в PATH."
        }
        $venv = Join-Path $apiDir '.venv'
        $py = Join-Path $venv 'Scripts\python.exe'
        if (-not (Test-Path $py)) {
            Write-Note "Создание venv: $venv"
            & python -m venv $venv
            if ($LASTEXITCODE -ne 0) { Fail "python -m venv завершился с кодом $LASTEXITCODE." }
        }
        else {
            Write-Note "venv уже есть, переиспользуем."
        }
        & $py -m pip install --upgrade pip --quiet 2>&1 | ForEach-Object { Write-Note ([string]$_) }
        & $py -m pip install -e $apiDir --quiet 2>&1 | ForEach-Object { Write-Note ([string]$_) }
        if ($LASTEXITCODE -ne 0) { Fail "Установка зависимостей API завершилась с кодом $LASTEXITCODE." }
        Write-Ok "API готов: $py -m uvicorn app.main:app --reload --port 8000"
    }

    # ----------------------------------------------------------------------- Web
    $webDir = Join-Path $root 'web'
    if ($SkipWeb) {
        Write-Step "Web: пропущено (-SkipWeb)"
    }
    elseif (-not (Test-Path (Join-Path $webDir 'package.json'))) {
        Write-Step "Web: пропущено (нет web/package.json)"
    }
    else {
        Write-Step "Web (npm-зависимости)"
        if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
            Fail "Команда 'npm' не найдена в PATH."
        }
        Push-Location $webDir
        try {
            if (Test-Path 'node_modules') {
                Write-Note "node_modules уже есть, установка пропущена."
            }
            elseif (Test-Path 'package-lock.json') {
                Write-Note "npm ci"
                & npm ci 2>&1 | ForEach-Object { Write-Note ([string]$_) }
                if ($LASTEXITCODE -ne 0) { Fail "npm ci завершился с кодом $LASTEXITCODE." }
            }
            else {
                Write-Note "npm install"
                & npm install 2>&1 | ForEach-Object { Write-Note ([string]$_) }
                if ($LASTEXITCODE -ne 0) { Fail "npm install завершился с кодом $LASTEXITCODE." }
            }
        }
        finally { Pop-Location }
        Write-Ok "Web готов: cd web; npm run dev"
    }

    Write-Host ""
    Write-Host "Готово." -ForegroundColor Green
    exit 0
}
catch {
    Write-Host ""
    Write-Host ("ОШИБКА: " + $_.Exception.Message) -ForegroundColor Red
    exit 1
}
