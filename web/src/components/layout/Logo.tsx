/** Логотип ТОиР-Проф: знак (шестерня в градиенте) + название. */

interface LogoProps {
  size?: number;
  /** Показывать текстовую часть. */
  withText?: boolean;
  compact?: boolean;
  className?: string;
}

export function Logo({ size = 34, withText = true, compact = false, className }: LogoProps): JSX.Element {
  return (
    <span className={className} style={{ display: 'inline-flex', alignItems: 'center', gap: 10 }}>
      <svg
        width={size}
        height={size}
        viewBox="0 0 40 40"
        role="img"
        aria-label="ТОиР-Проф"
        style={{ flex: 'none' }}
      >
        <defs>
          <linearGradient id="toir-mark" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#3b82f6" />
            <stop offset="55%" stopColor="#2563eb" />
            <stop offset="100%" stopColor="#0e7490" />
          </linearGradient>
        </defs>
        <rect width="40" height="40" rx="11" fill="url(#toir-mark)" />
        <g stroke="#ffffff" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" fill="none">
          <circle cx="20" cy="20" r="5.2" />
          <path d="M20 8.6v3.1M20 28.3v3.1M8.6 20h3.1M28.3 20h3.1M12 12l2.2 2.2M25.8 25.8l2.2 2.2M28 12l-2.2 2.2M14.2 25.8 12 28" />
        </g>
      </svg>
      {withText && !compact && (
        <span style={{ display: 'flex', flexDirection: 'column', lineHeight: 1.15 }}>
          <span style={{ fontSize: 14.5, fontWeight: 700, letterSpacing: '-0.01em' }}>ТОиР-Проф</span>
          <span style={{ fontSize: 10, letterSpacing: '0.09em', textTransform: 'uppercase', opacity: 0.66 }}>
            ТО и ремонт 2027
          </span>
        </span>
      )}
    </span>
  );
}
