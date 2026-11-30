import type { ReactNode } from 'react';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import { formatNumber, formatShortDate } from '@/lib/format';

import { ChartCard } from './ChartCard';
import { ChartTooltip } from './ChartTooltip';

export interface LinePoint {
  period: string;
  created: number;
  completed: number;
}

interface LineCardProps {
  title: string;
  subtitle?: string;
  data: LinePoint[];
  loading?: boolean;
  error?: unknown;
  onRetry?: () => void;
  onPointClick?: (period: string) => void;
  height?: number;
  emptyText?: string;
  actions?: ReactNode;
  footer?: ReactNode;
}

/** Линейный график «создано / завершено» с детализацией по клику на точку. */
export function LineCard({
  title,
  subtitle,
  data,
  loading = false,
  error,
  onRetry,
  onPointClick,
  height = 228,
  emptyText,
  actions,
  footer,
}: LineCardProps): JSX.Element {
  const handleChartClick = (state: unknown) => {
    const activeLabel = (state as { activeLabel?: string | number }).activeLabel;
    if (activeLabel !== undefined && onPointClick) onPointClick(String(activeLabel));
  };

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
        <LineChart
          data={data}
          margin={{ top: 8, right: 12, bottom: 0, left: -18 }}
          onClick={handleChartClick}
        >
          <CartesianGrid strokeDasharray="3 4" stroke="#e8edf5" vertical={false} />
          <XAxis
            dataKey="period"
            tickFormatter={(value: string) => formatShortDate(value)}
            tickLine={false}
            axisLine={{ stroke: '#e2e8f0' }}
            minTickGap={22}
            tick={{ fontSize: 11, fill: '#64748b' }}
          />
          <YAxis
            allowDecimals={false}
            tickLine={false}
            axisLine={false}
            width={44}
            tick={{ fontSize: 11, fill: '#64748b' }}
          />
          <Tooltip
            content={
              <ChartTooltip
                formatValue={(value) => formatNumber(value, 0)}
                formatLabel={(label) => formatShortDate(label)}
              />
            }
            wrapperStyle={{ outline: 'none' }}
          />
          <Legend
            verticalAlign="top"
            align="right"
            height={24}
            iconType="plainline"
            iconSize={14}
            wrapperStyle={{ fontSize: 12, paddingBottom: 4 }}
          />
          <Line
            type="monotone"
            dataKey="created"
            name="Создано"
            stroke="#2563eb"
            strokeWidth={2}
            dot={false}
            activeDot={{ r: 4, cursor: onPointClick ? 'pointer' : 'default' }}
            animationDuration={600}
          />
          <Line
            type="monotone"
            dataKey="completed"
            name="Выполнено"
            stroke="#15803d"
            strokeWidth={2}
            dot={false}
            activeDot={{ r: 4, cursor: onPointClick ? 'pointer' : 'default' }}
            animationDuration={600}
          />
        </LineChart>
      </ResponsiveContainer>
      <span className="sr-only">График динамики заявок</span>
    </ChartCard>
  );
}
