import type { ReactNode } from 'react';

import styles from './Card.module.css';

interface CardProps {
  title?: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  className?: string;
  /** Убрать внутренние отступы (для таблиц и графиков). */
  flush?: boolean;
  id?: string;
}

/** Базовый контейнер дизайн-системы: карточка с заголовком и действиями. */
export function Card({
  title,
  subtitle,
  actions,
  children,
  footer,
  className,
  flush = false,
  id,
}: CardProps): JSX.Element {
  const hasHeader = Boolean(title || subtitle || actions);
  return (
    <section id={id} className={[styles.card, className].filter(Boolean).join(' ')}>
      {hasHeader && (
        <header className={styles.header}>
          <div className={styles.headings}>
            {title && <h2 className={styles.title}>{title}</h2>}
            {subtitle && <p className={styles.subtitle}>{subtitle}</p>}
          </div>
          {actions && <div className={styles.actions}>{actions}</div>}
        </header>
      )}
      <div className={flush ? styles.bodyFlush : styles.body}>{children}</div>
      {footer && <footer className={styles.footer}>{footer}</footer>}
    </section>
  );
}
