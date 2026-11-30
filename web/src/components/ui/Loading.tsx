/** Индикаторы загрузки: спиннер, скелетоны, скелетон-таблица. */

import styles from './States.module.css';

export function Spinner({ size = 18, label }: { size?: number; label?: string }): JSX.Element {
  return (
    <span className={styles.spinnerWrap} role="status" aria-live="polite">
      <span
        className={styles.spinner}
        style={{ width: size, height: size, borderWidth: Math.max(2, Math.round(size / 9)) }}
      />
      {label && <span className={styles.spinnerLabel}>{label}</span>}
    </span>
  );
}

export function Skeleton({
  width,
  height = 12,
  className,
}: {
  width?: number | string;
  height?: number;
  className?: string;
}): JSX.Element {
  return (
    <span
      className={['skeleton', className].filter(Boolean).join(' ')}
      style={{ display: 'block', width: width ?? '100%', height }}
      aria-hidden="true"
    />
  );
}

export function SkeletonText({ lines = 3 }: { lines?: number }): JSX.Element {
  return (
    <span className={styles.skeletonStack} aria-hidden="true">
      {Array.from({ length: lines }, (_, index) => (
        <Skeleton key={index} width={index === lines - 1 ? '65%' : '100%'} />
      ))}
    </span>
  );
}

export function SkeletonTable({ rows = 6, columns = 5 }: { rows?: number; columns?: number }): JSX.Element {
  return (
    <div className={styles.skeletonTable} role="status" aria-label="Загрузка данных">
      <div className={styles.skeletonRow} style={{ opacity: 0.7 }}>
        {Array.from({ length: columns }, (_, index) => (
          <Skeleton key={index} height={10} width={index === 0 ? '60%' : '80%'} />
        ))}
      </div>
      {Array.from({ length: rows }, (_, row) => (
        <div key={row} className={styles.skeletonRow}>
          {Array.from({ length: columns }, (_, column) => (
            <Skeleton
              key={column}
              height={12}
              width={column === 0 ? '70%' : `${45 + ((row + column) % 4) * 12}%`}
            />
          ))}
        </div>
      ))}
    </div>
  );
}

export function SkeletonChart({ height = 220 }: { height?: number }): JSX.Element {
  return (
    <div className={styles.skeletonChart} style={{ height }} role="status" aria-label="Загрузка графика">
      <div className={styles.skeletonBars}>
        {[42, 68, 54, 82, 60, 74, 48].map((value, index) => (
          <Skeleton key={index} height={value} width="100%" />
        ))}
      </div>
    </div>
  );
}
