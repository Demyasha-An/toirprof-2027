import type { ReactNode } from 'react';

import { toneFor, type BadgeTone } from '@/lib/constants';

export function Badge({
  children,
  tone = 'neutral',
  plain = false,
  title,
}: {
  children: ReactNode;
  tone?: BadgeTone;
  plain?: boolean;
  title?: string;
}): JSX.Element {
  return (
    <span
      className={['badge', `badge--${tone}`, plain ? 'badge--plain' : ''].filter(Boolean).join(' ')}
      title={title}
    >
      {children}
    </span>
  );
}

/** Бейдж статуса/приоритета с единой цветовой семантикой. */
export function StatusBadge({ value }: { value: string | null | undefined }): JSX.Element {
  if (!value) return <span className="muted">—</span>;
  return <Badge tone={toneFor(value)}>{value}</Badge>;
}

export function CountBadge({ value }: { value: number }): JSX.Element {
  return <span className="badge badge--neutral badge--plain">{value}</span>;
}
