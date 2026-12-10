 <#
 .SYNOPSIS
     Применяет пакет БД «ТОиР-Проф» строго по порядку и останавливается
     на первой ошибке.

 .EXAMPLE
     .\run_all.ps1 -User postgres -Database toirprof_train

 .EXAMPLE
     .\run_all.ps1 -User toirprof -Database toirprof_train -SkipOptional

 .NOTES
     Имя параметра -Server, а не -Host: в PowerShell переменная $Host
     служебная и только для чтения.
 #>
[CmdletBinding()]
param(
    [string]$Server   = '127.0.0.1',
    [int]   $Port     = 5432,
    [string]$User     = 'postgres',
    [string]$Database = 'toirprof_train',
    [string]$Dir      = $PSScriptRoot,
    [switch]$SkipOptional,
    [switch]$SkipVerify
)

$ErrorActionPreference = 'Stop'

# Файлы в кодировке UTF-8: без этого на русской Windows psql прочитает их
# в однобайтовой кодировке и испортит кириллицу.
$env:PGCLIENTENCODING = 'UTF8'

# --- ищем psql -----------------------------------------------------------
$psql = 'psql'
if (-not (Get-Command psql -ErrorAction SilentlyContinue)) {
    $found = Get-ChildItem 'C:\Program Files\PostgreSQL\*\bin\psql.exe' -ErrorAction SilentlyContinue | Sort-Object FullName | Select-Object -Last 1
    if (-not $found) {
        throw 'psql не найден. Добавьте C:\Program Files\PostgreSQL\<версия>\bin в PATH или укажите путь вручную.'
    }
    $psql = $found.FullName
}
Write-Host "psql: $psql"

# --- порядок файлов ------------------------------------------------------
$files = @(
    '01_schema.sql',
    '02_functions.sql',
    '03_triggers.sql'
)
if (-not $SkipOptional) { $files += '04_triggers_optional.sql' }
$files += '05_seed.sql'
if (-not $SkipVerify)    { $files += '06_verify.sql' }

# --- применение ----------------------------------------------------------
foreach ($f in $files) {
    $path = Join-Path $Dir $f
    if (-not (Test-Path $path)) { throw "Нет файла: $path" }

    Write-Host ''
    Write-Host "=== $f ===" -ForegroundColor Cyan

    $args = @(
        '-h', $Server,
        '-p', $Port,
        '-U', $User,
        '-d', $Database,
        '-v', 'ON_ERROR_STOP=1',
        '-c', "SET client_encoding TO 'UTF8'",
        '-f', $path
    )
    & $psql @args

    if ($LASTEXITCODE -ne 0) {
        Write-Host ''
        Write-Host "Ошибка в файле $f — дальше не идём." -ForegroundColor Red
        Write-Host 'Смотрите последние строки вывода: там видно, на каком операторе упало.' -ForegroundColor Red
        exit 1
    }
}

Write-Host ''
Write-Host 'Все файлы применены.' -ForegroundColor Green
if (-not $SkipVerify) {
    Write-Host 'В конце вывода 06_verify.sql — таблица проверок и строка total / passed / failed.'
    Write-Host 'failed должно быть 0.'
}
