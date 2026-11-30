import type { ReactNode } from 'react';
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts';

import { colorFor } from '@/lib/constants';
import { formatNumber, formatPercent } from '@/lib/format';

import { ChartCard } from './ChartCard';
import { ChartTooltip } from './ChartTooltip';

import styles from './Charts.module.css';

export interface PieSlice {
  id?: number | null;
  label: string;
  value: number;
  percent?: number | null;
}

interface PieCardProps {
  title: string;
  subtitle?: string;
  data: PieSlice[];
  loading?: boolean;
  error?: unknown;
  onRetry?: () => void;
  /** Клик по сектору/строке легенды — детализация. */
  onSliceClick?: (slice: PieSlice) => void;
  formatValue?: (value: number) => string;
  height?: number;
  emptyText?: string;
  actions?: ReactNode;
  footer?: ReactNode;
}

export function PieCard({
  title,
  subtitle,
  data,
  loading = false,
  error,
  onRetry,
  onSliceClick,
  formatValue = (value) => formatNumber(value, 0),
  height = 228,
  emptyText,
  actions,
  footer,
}: PieCardProps): JSX.Element {
  const total = data.reduce((sum, slice) => sum + slice.value, 0);
  const hasData = data.length > 0 && total > 0;

  const handleClick = (entry: unknown) => {
    const slice = (entry as { payload?: PieSlice }).payload;
    if (slice && onSliceClick) onSliceClick(slice);
  };

  return (
    <ChartCard
      title={title}
      subtitle={subtitle}
      actions={actions}
      loading={loading}
      error={error}
      onRetry={onRetry}
      empty={!loading && !error && !hasData}
      emptyText={emptyText}
      height={height}
      footer={footer}
    >
      <ResponsiveContainer width="100%" height={height}>
        <PieChart>
          <Pie
            data={data}
            dataKey="value"
            nameKey="label"
            innerRadius="56%"
            outerRadius="84%"
            paddingAngle={1.5}
            stroke="#ffffff"
            strokeWidth={1.5}
            onClick={handleClick}
            isAnimationActive
            animationDuration={500}
          >
            {data.map((slice, index) => (
              <Cell
                key={`${slice.label}-${index}`}
                fill={colorFor(slice.label, index)}
                cursor={onSliceClick ? 'pointer' : 'default'}
              />
            ))}
          </Pie>
          <Tooltip
            content={<ChartTooltip formatValue={formatValue} />}
            wrapperStyle={{ outline: 'none' }}
          />
        </PieChart>
      </ResponsiveContainer>

      <ul className={styles.legend}>
        {data.map((slice, index) => {
          const share = slice.percent ?? (total > 0 ? (slice.value / total) * 100 : 0);
          const content = (
            <>
              <span
                className={styles.legendDot}
                style={{ background: colorFor(slice.label, index) }}
                aria-hidden="true"
              />
              <span className={styles.legendLabel} title={slice.label}>
                {slice.label}
              </span>
              <span className={styles.legendValue}>{formatValue(slice.value)}</span>
              <span className={styles.legendShare}>{formatPercent(share, 0)}</span>
            </>
          );
          return (
            <li key={`${slice.label}-${index}`}>
              {onSliceClick ? (
                <button
                  type="button"
                  className={[styles.legendItem, styles['legendItem--clickable']].join(' ')}
                  onClick={() => onSliceClick(slice)}
                  title={`Показать: ${slice.label}`}
                >
                  {content}
                </button>
              ) : (
                <span className={styles.legendItem}>{content}</span>
              )}
            </li>
          );
        })}
      </ul>
    </ChartCard>
  );
}
