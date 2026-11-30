import type { ReactNode } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import { CHART_COLORS } from '@/lib/constants';
import { formatNumber } from '@/lib/format';

import { ChartCard } from './ChartCard';
import { ChartTooltip } from './ChartTooltip';

export interface BarDatum {
  id?: number | null;
  label: string;
  value: number;
  /** Подпись в подсказке (например, «12 заявок»). */
  meta?: string;
  color?: string;
}

interface BarCardProps {
  title: string;
  subtitle?: string;
  data: BarDatum[];
  /** horizontal — полосы слева направо (топ-5), vertical — столбцы. */
  orientation?: 'horizontal' | 'vertical';
  valueName?: string;
  loading?: boolean;
  error?: unknown;
  onRetry?: () => void;
  onBarClick?: (item: BarDatum) => void;
  formatValue?: (value: number) => string;
  /** Ширина подписи категории в горизонтальном режиме, px. */
  categoryWidth?: number;
  height?: number;
  emptyText?: string;
  actions?: ReactNode;
  footer?: ReactNode;
}

export function BarCard({
  title,
  subtitle,
  data,
  orientation = 'vertical',
  valueName = 'Значение',
  loading = false,
  error,
  onRetry,
  onBarClick,
  formatValue = (value) => formatNumber(value, 0),
  categoryWidth = 86,
  height = 240,
  emptyText,
  actions,
  footer,
}: BarCardProps): JSX.Element {
  const handleClick = (entry: unknown) => {
    const payload = (entry as { payload?: BarDatum }).payload;
    if (payload && onBarClick) onBarClick(payload);
  };

  const cells = data.map((item, index) => (
    <Cell
      key={`${item.label}-${index}`}
      fill={item.color ?? CHART_COLORS[index % CHART_COLORS.length]}
      cursor={onBarClick ? 'pointer' : 'default'}
    />
  ));

  return (
    <ChartCard
      title={title}
      subtitle={subtitle}
      actions={actions}
      loading={loading}
      error={error}
      onRetry={onRetry}
      empty={!loading && !error && data.length === 0}
      emptyText={emptyText}
      height={height}
      footer={footer}
      stacked
    >
      <ResponsiveContainer width="100%" height={height}>
        {orientation === 'horizontal' ? (
          <BarChart
            data={data}
            layout="vertical"
            margin={{ top: 4, right: 20, bottom: 0, left: 0 }}
            barCategoryGap={10}
          >
            <XAxis type="number" hide />
            <YAxis
              type="category"
              dataKey="label"
              width={categoryWidth}
              tickLine={false}
              axisLine={false}
              tick={{ fontSize: 10.5, fill: '#475569' }}
            />
            <Tooltip
              content={<ChartTooltip formatValue={formatValue} />}
              cursor={{ fill: 'rgba(37, 99, 235, 0.05)' }}
              wrapperStyle={{ outline: 'none' }}
            />
            <Bar
              dataKey="value"
              name={valueName}
              radius={[0, 4, 4, 0]}
              barSize={16}
              onClick={handleClick}
              isAnimationActive
              animationDuration={500}
            >
              {cells}
            </Bar>
          </BarChart>
        ) : (
          <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
            <CartesianGrid strokeDasharray="3 4" stroke="#e8edf5" vertical={false} />
            <XAxis
              dataKey="label"
              tickLine={false}
              axisLine={{ stroke: '#e2e8f0' }}
              interval="preserveStartEnd"
              minTickGap={18}
              tick={{ fontSize: 10.5, fill: '#475569' }}
            />
            <YAxis
              allowDecimals={false}
              tickLine={false}
              axisLine={false}
              width={44}
              tick={{ fontSize: 11, fill: '#64748b' }}
            />
            <Tooltip
              content={<ChartTooltip formatValue={formatValue} />}
              cursor={{ fill: 'rgba(37, 99, 235, 0.05)' }}
              wrapperStyle={{ outline: 'none' }}
            />
            <Bar
              dataKey="value"
              name={valueName}
              radius={[4, 4, 0, 0]}
              barSize={34}
              onClick={handleClick}
              isAnimationActive
              animationDuration={500}
            >
              {cells}
            </Bar>
          </BarChart>
        )}
      </ResponsiveContainer>
    </ChartCard>
  );
}
