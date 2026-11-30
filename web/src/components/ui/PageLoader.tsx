/** Полноэкранный/контентный индикатор загрузки чанка страницы. */

import { Spinner } from './Loading';

export function PageLoader({ label = 'Загрузка раздела…' }: { label?: string }): JSX.Element {
  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        minHeight: '50vh',
        width: '100%',
      }}
      role="status"
      aria-live="polite"
    >
      <Spinner size={26} label={label} />
    </div>
  );
}
