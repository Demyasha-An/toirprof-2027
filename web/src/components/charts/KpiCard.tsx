import type { ReactNode } from 'react';

import { Icon } from '@/components/ui/Icon';
import type { IconName } from '@/lib/constants';
import { formatNumber, formatPercent } from '@/lib/format';

import styles from './KpiCard.module.css';

export interface KpiTrend {
  /** Изменение, %; null — нет базы для сравнения. */
  value: number | null;
  direction: 'up' | 'down' | 'flat';
  label: string;
  /** Хорошо ли это для показателя (рост простоев — плохо). */
  positiveIsGood?: boolean;
}

interface KpiCardProps {
  title: string;
  value: string;
  unit?: string;
  hint?: string;
  trend?: KpiTrend;
  icon: IconName;
  tone?: 'blue' | 'teal' | 'green' | 'amber' | 'red' | 'violet';
  loading?: boolean;
  onClick?: () => void;
  /** Дополнительная подпись внизу (например, «в ремонте 2»). */
  detail?: ReactNode;
}

export function KpiCard({
  title,
  value,
  unit,
  hint,
  trend,
  icon,
  tone = 'blue',
  loading = false,
  onClick,
  detail,
}: KpiCardProps): JSX.Element {
  const trendPositive =
    trend && trend.direction !== 'flat'
      ? (trend.direction === 'up') === (trend.positiveIsGood ?? true)
      : null;

  const body = (
    <>
      <div className={styles.top}>
        <span className={[styles.icon, styles[tone]].join(' ')} aria-hidden="true">
          <Icon name={icon} size={17} />
        </span>
        <span className={styles.title}>{title}</span>
      </div>

      {loading ? (
        <div className={styles.valueSkeleton}>
          <span className="skeleton" style={{ width: '58%', height: 26, display: 'block' }} />
        </div>
      ) : (
        <p className={styles.value}>
          {value}
          {unit && <span className={styles.unit}>{unit}</span>}
        </p>
      )}

      <div className={styles.bottom}>
        {trend &&
          (trend.value === null ? (
            <span className={[styles.trend, styles.flat].join(' ')} title={trend.label}>
              <Icon name="minus" size={11} strokeWidth={2.4} />
              нет базы
            </span>
          ) : (
            <span
              className={[
                styles.trend,
                trendPositive === null
                  ? styles.flat
                  : trendPositive
                    ? styles.good
                    : styles.bad,
              ].join(' ')}
              title={trend.label}
            >
              <Icon
                name={trend.direction === 'up' ? 'arrow-up' : trend.direction === 'down' ? 'arrow-down' : 'minus'}
                size={11}
                strokeWidth={2.4}
              />
              {formatPercent(Math.abs(trend.value), 1)}
            </span>
          ))}
        {hint && <span className={styles.hint}>{hint}</span>}
      </div>

      {detail && <div className={styles.detail}>{detail}</div>}
    </>
  );

  if (onClick) {
    return (
      <button
        type="button"
        className={[styles.card, styles.clickable].join(' ')}
        onClick={onClick}
        title={`${title}: открыть детализацию`}
      >
        {body}
      </button>
    );
  }

  return <section className={styles.card}>{body}</section>;
}

/** Компактная строка «метка — значение» для подписи под KPI. */
export function KpiDetail({ items }: { items: Array<{ label: string; value: number | string }> }): JSX.Element {
  return (
    <span className={styles.detailRow}>
      {items.map((item) => (
        <span key={item.label} className={styles.detailItem}>
          <span className={styles.detailLabel}>{item.label}</span>
          <span className={styles.detailValue}>
            {typeof item.value === 'number' ? formatNumber(item.value) : item.value}
          </span>
        </span>
      ))}
    </span>
  );
}
