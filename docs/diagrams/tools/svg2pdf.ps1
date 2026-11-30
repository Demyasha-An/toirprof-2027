<#
.SYNOPSIS
    Экспорт SVG в одностраничный PDF средствами Chromium (Edge/Chrome headless).
.DESCRIPTION
    powershell -File tools/svg2pdf.ps1 activity-maintenance.svg
    Нужен установленный Edge или Chrome.

    Размер страницы подбирается по размеру самой диаграммы, поэтому каждая
    диаграмма попадает ровно на одну страницу и не разрезается.
#>
param(
    [Parameter(Mandatory = $true)][string]$Svg,
    [string]$Out,
    # Максимальная длина большей стороны страницы, мм (A3 = 420).
    [double]$MaxSideMm = 420
)

$ErrorActionPreference = 'Stop'
$svgPath = (Resolve-Path $Svg).Path
if (-not $Out) { $Out = [System.IO.Path]::ChangeExtension($svgPath, '.pdf') }
$htmlPath = [System.IO.Path]::ChangeExtension($svgPath, '.export.html')

$svg = Get-Content $svgPath -Raw -Encoding UTF8

# PlantUML пишет размеры в атрибутах корневого <svg>: width="1234px" height="567px".
$wRaw = [regex]::Match($svg, '<svg[^>]*\bwidth="([0-9.]+)(px|pt)?"').Groups[1].Value
$hRaw = [regex]::Match($svg, '<svg[^>]*\bheight="([0-9.]+)(px|pt)?"').Groups[1].Value
if (-not $wRaw -or -not $hRaw) { throw "Не удалось определить размеры SVG: $Svg" }

# px -> мм при 96 dpi; pt -> мм (1 pt = 25.4/72 мм).
$wMm = [double]$wRaw / 96.0 * 25.4
$hMm = [double]$hRaw / 96.0 * 25.4

$maxSide = [Math]::Max($wMm, $hMm)
$scale = if ($maxSide -gt $MaxSideMm) { $MaxSideMm / $maxSide } else { 1.0 }
$wMm = [Math]::Round($wMm * $scale, 2)
$hMm = [Math]::Round($hMm * $scale, 2)

$html = "<!doctype html><html><head><meta charset='utf-8'>" +
        "<style>@page { size: $($wMm + 1)mm $($hMm + 1)mm; margin: 0; }" +
        "html, body { margin: 0; padding: 0; width: ${wMm}mm; height: ${hMm}mm; overflow: hidden; }" +
        "#sheet { position: absolute; left: 0; top: 0; width: ${wMm}mm; height: ${hMm}mm; overflow: hidden; }" +
        "#sheet svg { display: block; width: ${wMm}mm !important; height: ${hMm}mm !important; }" +
        "</style></head><body><div id='sheet'>" +
        $svg + "</div></body></html>"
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
Write-Host ("OK {0} ({1} КБ, {2}x{3} мм)" -f $Out, [math]::Round($size / 1KB), $wMm, $hMm)
