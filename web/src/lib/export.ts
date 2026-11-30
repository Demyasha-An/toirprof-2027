/** Клиентские выгрузки: CSV (Excel-совместимый) и PNG для графиков. */

export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export interface CsvColumn<T> {
  key: string;
  title: string;
  value: (row: T) => string | number | boolean | null | undefined;
}

function escapeCell(value: string): string {
  if (/[";\n\r]/.test(value)) return `"${value.replaceAll('"', '""')}"`;
  return value;
}

/** CSV с BOM и «;» — открывается в Excel без мастеров импорта. */
export function exportCsv<T>(filename: string, columns: CsvColumn<T>[], rows: T[]): void {
  const header = columns.map((column) => escapeCell(column.title)).join(';');
  const body = rows.map((row) =>
    columns
      .map((column) => {
        const raw = column.value(row);
        if (raw === null || raw === undefined) return '';
        if (typeof raw === 'boolean') return raw ? 'да' : 'нет';
        return escapeCell(String(raw).replace('.', ','));
      })
      .join(';'),
  );
  const csv = `\uFEFF${[header, ...body].join('\r\n')}`;
  downloadBlob(new Blob([csv], { type: 'text/csv;charset=utf-8;' }), filename);
}

/** Экспорт SVG-графика Recharts в PNG (2× для печати и презентации). */
export async function exportSvgAsPng(container: HTMLElement | null, filename: string): Promise<void> {
  const svg = container?.querySelector('svg');
  if (!svg) throw new Error('На странице не найден SVG-график для экспорта');

  const clone = svg.cloneNode(true) as SVGSVGElement;
  const rect = svg.getBoundingClientRect();
  const width = Math.max(Math.round(rect.width), 320);
  const height = Math.max(Math.round(rect.height), 200);
  clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
  clone.setAttribute('width', String(width));
  clone.setAttribute('height', String(height));

  // Стили Recharts заданы атрибутами, но цвета текста берём из темы.
  const serialized = new XMLSerializer().serializeToString(clone);
  const svgBlob = new Blob([serialized], { type: 'image/svg+xml;charset=utf-8' });
  const url = URL.createObjectURL(svgBlob);

  try {
    const image = await new Promise<HTMLImageElement>((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error('Не удалось отрисовать график'));
      img.src = url;
    });

    const scale = 2;
    const canvas = document.createElement('canvas');
    canvas.width = width * scale;
    canvas.height = height * scale;
    const context = canvas.getContext('2d');
    if (!context) throw new Error('Canvas 2D недоступен в этом браузере');
    context.fillStyle = '#ffffff';
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.scale(scale, scale);
    context.drawImage(image, 0, 0, width, height);

    const pngBlob = await new Promise<Blob | null>((resolve) =>
      canvas.toBlob(resolve, 'image/png'),
    );
    if (!pngBlob) throw new Error('Не удалось сформировать PNG');
    downloadBlob(pngBlob, filename);
  } finally {
    URL.revokeObjectURL(url);
  }
}
