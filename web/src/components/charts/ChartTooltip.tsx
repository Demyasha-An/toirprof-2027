import { formatNumber } from '@/lib/format';

import styles from './Charts.module.css';

export interface TooltipEntry {
  name?: string | number;
  value?: number | string;
  color?: string;
  dataKey?: string | number;
  payload?: unknown;
}

interface ChartTooltipProps {
  active?: boolean;
  payload?: ReadonlyArray<TooltipEntry>;
  label?: string | number;
  formatValue?: (value: number) => string;
  formatLabel?: (label: string) => string;
  /** Скрыть строку легенды с данным dataKey (например, служебную). */
  hideKeys?: string[];
}

/** Единая подсказка графиков: тёмная карточка со значением и цветом серии. */
export function ChartTooltip({
  active,
  payload,
  label,
  formatValue = (value) => formatNumber(value, 0),
  formatLabel,
  hideKeys = [],
}: ChartTooltipProps): JSX.Element | null {
  if (!active || !payload || payload.length === 0) return null;

  const rows = payload.filter(
    (entry) => !hideKeys.includes(String(entry.dataKey ?? entry.name ?? '')),
  );
  if (rows.length === 0) return null;

  const heading =
    label !== undefined && label !== null && String(label).length > 0
      ? formatLabel
        ? formatLabel(String(label))
        : String(label)
      : '';

  return (
    <div className={styles.tooltip} role="presentation">
      {heading && <p className={styles.tooltipTitle}>{heading}</p>}
      {rows.map((entry, index) => {
        const numeric = Number(entry.value);
        return (
          <div className={styles.tooltipRow} key={`${String(entry.name)}-${index}`}>
            <span
              className={styles.tooltipDot}
              style={{ background: entry.color ?? '#94a3b8' }}
              aria-hidden="true"
            />
            <span>{String(entry.name ?? '')}</span>
            <span className={styles.tooltipValue}>
              {Number.isFinite(numeric) ? formatValue(numeric) : String(entry.value ?? '—')}
            </span>
          </div>
        );
      })}
    </div>
  );
}
