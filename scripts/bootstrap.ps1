#requires -Version 5.1
<#
.SYNOPSIS
    Подготовка окружения ТОиР-Проф: БД, API, Web.
.DESCRIPTION
    Идемпотентный скрипт. Запускать из корня проекта или из любого каталога:
        powershell -ExecutionPolicy Bypass -File scripts/bootstrap.ps1
#>
[CmdletBinding()]
param(
    [switch]$SkipDb,
    [switch]$SkipApi,
    [switch]$SkipWeb,
    [switch]$RecreateDb
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Write-Host "Проект: $root" -ForegroundColor Cyan

function Require-Command([string]$Name) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "Не найдена команда '$Name'. Установите её и повторите."
    }
}

# ---------- .env ----------
$envFile = Join-Path $root '.env'
$envExample = Join-Path $root '.env.example'
if (-not (Test-Path $envFile)) {
    Copy-Item $envExample $envFile
    Write-Host "Создан .env из .env.example. Замените пароль и JWT_SECRET." -ForegroundColor Yellow
}

# ---------- База данных ----------
if (-not $SkipDb) {
    Require-Command docker
    docker info *> $null
    if ($LASTEXITCODE -ne 0) {
        throw "Docker-демон не запущен. Запустите Docker Desktop: docker desktop start"
    }
    Push-Location (Join-Path $root 'db')
    try {
        if ($RecreateDb) {
            Write-Host "Пересоздание контейнера и данных..." -ForegroundColor Yellow
            docker compose down -v
        }
        docker compose up -d
        Write-Host "Ожидание готовности PostgreSQL..." -ForegroundColor Cyan
        $deadline = (Get-Date).AddMinutes(2)
        do {
            Start-Sleep -Seconds 2
            $state = docker inspect --format '{{.State.Health.Status}}' toirprof-postgres 2>$null
        } until ($state -eq 'healthy' -or (Get-Date) -gt $deadline)
        if ($state -ne 'healthy') { throw "PostgreSQL не стал healthy за 2 минуты (state=$state)." }

        Write-Host "Применение SQL-пакета..." -ForegroundColor Cyan
        $files = @('01_schema.sql','02_functions.sql','03_triggers.sql','04_seed.sql','05_verify.sql')
        foreach ($f in $files) {
            Write-Host "  -> $f"
            # SQL-файлы читаются внутри контейнера из /sql — без проблем с кодировкой PowerShell.
            docker exec toirprof-postgres psql -v ON_ERROR_STOP=1 -U toirprof -d toirprof -q -f "/sql/$f"
            if ($LASTEXITCODE -ne 0) { throw "Ошибка при выполнении $f" }
        }
        Write-Host "SQL-пакет применён. Ожидается 54/54 PASS." -ForegroundColor Green
    }
    finally { Pop-Location }
}

# ---------- API ----------
$apiDir = Join-Path $root 'api'
if (-not $SkipApi -and (Test-Path (Join-Path $apiDir 'pyproject.toml'))) {
    Require-Command python
    $venv = Join-Path $apiDir '.venv'
    if (-not (Test-Path $venv)) {
        Write-Host "Создание venv API..." -ForegroundColor Cyan
        python -m venv $venv
    }
    $py = Join-Path $venv 'Scripts\python.exe'
    Write-Host "Установка зависимостей API..." -ForegroundColor Cyan
    & $py -m pip install --upgrade pip --quiet
    & $py -m pip install -e $apiDir --quiet
    if ($LASTEXITCODE -ne 0) { throw "Не удалось установить зависимости API." }
    Write-Host "API готово: $py -m uvicorn app.main:app --reload --port 8000" -ForegroundColor Green
}

# ---------- Web ----------
$webDir = Join-Path $root 'web'
if (-not $SkipWeb -and (Test-Path (Join-Path $webDir 'package.json'))) {
    Require-Command npm
    Push-Location $webDir
    try {
        if (-not (Test-Path 'node_modules')) {
            Write-Host "Установка npm-зависимостей..." -ForegroundColor Cyan
            npm install
        } else {
            Write-Host "node_modules уже есть, пропускаем npm install." -ForegroundColor DarkGray
        }
    }
    finally { Pop-Location }
    Write-Host "Web готов: cd web; npm run dev" -ForegroundColor Green
}

Write-Host "`nГотово." -ForegroundColor Green
