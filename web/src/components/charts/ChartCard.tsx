import type { ReactNode } from 'react';

import { EmptyState, ErrorState } from '@/components/ui/Feedback';
import { SkeletonChart } from '@/components/ui/Loading';

import styles from './Charts.module.css';

interface ChartCardProps {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
  height?: number;
  loading?: boolean;
  error?: unknown;
  onRetry?: () => void;
  empty?: boolean;
  emptyText?: string;
  children: ReactNode;
  footer?: ReactNode;
  /** Увеличить область под график (легенда снизу). */
  stacked?: boolean;
}

/** Рамка графика: заголовок, состояния загрузки/ошибки/пустоты, тело. */
export function ChartCard({
  title,
  subtitle,
  actions,
  height = 240,
  loading = false,
  error,
  onRetry,
  empty = false,
  emptyText = 'Нет данных за выбранный период',
  children,
  footer,
  stacked = false,
}: ChartCardProps): JSX.Element {
  return (
    <section className={styles.card}>
      <header className={styles.header}>
        <div className={styles.headings}>
          <h2 className={styles.title}>{title}</h2>
          {subtitle && <p className={styles.subtitle}>{subtitle}</p>}
        </div>
        {actions && <div className={styles.actions}>{actions}</div>}
      </header>
      <div className={styles.body}>
        {error ? (
          <ErrorState error={error} onRetry={onRetry} compact />
        ) : loading ? (
          <SkeletonChart height={height} />
        ) : empty ? (
          <div style={{ minHeight: height }} className={styles.emptyWrap}>
            <EmptyState title="Нет данных" description={emptyText} compact icon="analytics" />
          </div>
        ) : (
          <div
            className={[styles.chartArea, stacked ? styles.stacked : ''].join(' ')}
            style={{ minHeight: height }}
          >
            {children}
          </div>
        )}
      </div>
      {footer && <footer className={styles.footer}>{footer}</footer>}
    </section>
  );
}
