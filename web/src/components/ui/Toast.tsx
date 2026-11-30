import { dismissToast, useToasts, type ToastItem } from '@/store/ui';

import { Icon } from './Icon';

import styles from './Toast.module.css';

const ICONS = {
  success: 'check',
  error: 'alert',
  warning: 'alert',
  info: 'info',
} as const;

function ToastCard({ item }: { item: ToastItem }): JSX.Element {
  return (
    <div className={[styles.toast, styles[item.kind]].join(' ')} role="status" aria-live="polite">
      <span className={styles.icon} aria-hidden="true">
        <Icon name={ICONS[item.kind]} size={16} strokeWidth={2} />
      </span>
      <div className={styles.content}>
        <p className={styles.title}>{item.title}</p>
        {item.description && <p className={styles.description}>{item.description}</p>}
      </div>
      <button
        type="button"
        className={styles.close}
        onClick={() => dismissToast(item.id)}
        aria-label="Закрыть уведомление"
      >
        <Icon name="close" size={13} />
      </button>
      <span className={styles.progress} style={{ animationDuration: `${item.ttl}ms` }} aria-hidden="true" />
    </div>
  );
}

/** Контейнер toast-уведомлений (успех/ошибка/предупреждение). */
export function ToastHost(): JSX.Element {
  const toasts = useToasts();
  return (
    <div className={styles.host} aria-label="Уведомления">
      {toasts.map((item) => (
        <ToastCard key={item.id} item={item} />
      ))}
    </div>
  );
}
