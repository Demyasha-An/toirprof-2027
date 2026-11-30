#!/usr/bin/env bash
# Пересборка всех UML-диаграмм: PNG + SVG + PDF.
# Запуск из корня проекта: bash docs/diagrams/render.sh
set -euo pipefail
cd "$(dirname "$0")"

JAR=tools/plantuml.jar
if [ ! -f "$JAR" ]; then
  echo "Нет $JAR. Скачайте: https://github.com/plantuml/plantuml/releases/latest/download/plantuml.jar"
  exit 1
fi

for f in *.puml; do
  [ "$f" = "wo2.puml" ] && continue
  base="${f%.puml}"
  echo "=== $base ==="
  java -jar "$JAR" -tpng -o . "$f"
  java -jar "$JAR" -tsvg -o . "$f"
done

echo "=== PDF через Chromium (Edge/Chrome) ==="
for svg in *.svg; do
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools/svg2pdf.ps1 "$svg"
done
