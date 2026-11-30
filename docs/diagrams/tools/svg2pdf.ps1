<#
.SYNOPSIS
    Экспорт SVG в одностраничный PDF средствами Chromium (Edge/Chrome headless).
.DESCRIPTION
    powershell -File tools/svg2pdf.ps1 activity-maintenance.svg
    Нужен установленный Edge или Chrome.
#>
param(
    [Parameter(Mandatory = $true)][string]$Svg,
    [string]$Out
)

$ErrorActionPreference = 'Stop'
$svgPath = (Resolve-Path $Svg).Path
if (-not $Out) { $Out = [System.IO.Path]::ChangeExtension($svgPath, '.pdf') }
$htmlPath = [System.IO.Path]::ChangeExtension($svgPath, '.export.html')

$svg = Get-Content $svgPath -Raw -Encoding UTF8
$html = "<!doctype html><html><head><meta charset='utf-8'>" +
        "<style>@page { size: A3 landscape; margin: 8mm; }" +
        "html, body { margin: 0; padding: 0; background: #fff; }" +
        "svg { width: 100%; height: auto; }</style></head><body>" +
        $svg + "</body></html>"
Set-Content -Path $htmlPath -Value $html -Encoding UTF8

$browsers = @(
    'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
    'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
    'C:\Program Files\Google\Chrome\Application\chrome.exe',
    'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe'
) | Where-Object { Test-Path $_ }

if (-not $browsers) { throw 'Не найден Edge или Chrome для экспорта в PDF.' }
$exe = $browsers[0]

if (Test-Path $Out) { Remove-Item $Out -Force }
$uri = ([System.Uri]$htmlPath).AbsoluteUri
& $exe --headless=new --disable-gpu --no-pdf-header-footer --print-to-pdf="$Out" $uri 2>$null

for ($i = 0; $i -lt 60; $i++) {
    if ((Test-Path $Out) -and (Get-Item $Out).Length -gt 4096) { break }
    Start-Sleep -Milliseconds 500
}

$size = if (Test-Path $Out) { (Get-Item $Out).Length } else { 0 }
Remove-Item $htmlPath -Force -ErrorAction SilentlyContinue
if ($size -lt 4096) { throw "PDF не создан или пуст: $Out ($size байт)" }
Write-Host ("OK {0} ({1} КБ)" -f $Out, [math]::Round($size / 1KB))
