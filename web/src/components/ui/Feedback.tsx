/** Пустые состояния, ошибки API и ошибки валидации полей. */

import type { ReactNode } from 'react';

import { ApiError } from '@/api/client';
import { classifyFailure } from '@/lib/network';
import { Icon } from './Icon';

import styles from './Feedback.module.css';

export function EmptyState({
  title,
  description,
  action,
  icon = 'info',
  compact = false,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
  icon?: 'info' | 'search' | 'orders' | 'calendar' | 'analytics' | 'check' | 'reports' | 'file';
  compact?: boolean;
}): JSX.Element {
  return (
    <div className={[styles.empty, compact ? styles.compact : ''].filter(Boolean).join(' ')}>
      <span className={styles.emptyIcon} aria-hidden="true">
        <Icon name={icon} size={22} />
      </span>
      <p className={styles.emptyTitle}>{title}</p>
      {description && <p className={styles.emptyText}>{description}</p>}
      {action && <div className={styles.emptyAction}>{action}</div>}
    </div>
  );
}

interface ErrorCopy {
  icon: 'alert' | 'lock' | 'search' | 'activity' | 'clock';
  title: string;
  description: string;
}

/** Подбирает понятный текст под HTTP-код ошибки API (400/403/404/409/429/500). */
export function describeError(error: unknown): ErrorCopy {
  if (error instanceof ApiError) {
    const kind = classifyFailure(error);

    if (kind === 'offline') {
      return {
        icon: 'activity',
        title: 'Нет подключения к сети',
        description:
          'Устройство не в сети. Проверьте Wi‑Fi или кабель — после восстановления связи нажмите «Повторить».',
      };
    }

    if (error.isNetworkError) {
      return {
        icon: 'activity',
        title: 'Сервер API недоступен',
        description:
          'Сеть есть, но API не отвечает. Проверьте, запущен ли сервер и прокси, затем повторите попытку.',
      };
    }

    if (kind === 'upstream') {
      return {
        icon: 'activity',
        title: 'Сервис недоступен',
        description: `${error.message} Это сбой шлюза или вышестоящего сервиса, а не запроса — повторите позже.`,
      };
    }

    switch (error.status) {
      case 400:
        return {
          icon: 'alert',
          title: 'Некорректный запрос',
          description: error.message,
        };
      case 401:
        return {
          icon: 'lock',
          title: 'Требуется авторизация',
          description: 'Сессия истекла. Войдите в систему заново.',
        };
      case 403:
        return {
          icon: 'lock',
          title: 'Недостаточно прав',
          description: `${error.message} Обратитесь к администратору, если доступ необходим по работе.`,
        };
      case 404:
        return {
          icon: 'search',
          title: 'Данные не найдены',
          description: error.message,
        };
      case 409:
        return {
          icon: 'alert',
          title: 'Конфликт данных',
          description: error.message,
        };
      case 410:
        return {
          icon: 'clock',
          title: 'Ссылка истекла',
          description: 'Временная ссылка на файл больше не действует — сформируйте отчёт заново.',
        };
      case 429:
        return {
          icon: 'activity',
          title: 'Слишком много запросов',
          description: 'Превышен предел частоты обращений. Повторите через минуту.',
        };
      default:
        return {
          icon: 'alert',
          title: error.status >= 500 ? 'Внутренняя ошибка API' : 'Ошибка запроса',
          description:
            error.status >= 500
              ? `${error.message} Это ответ самого API (HTTP ${error.status}), а не сбой сети или шлюза.`
              : error.message,
        };
    }
  }
  return {
    icon: 'alert',
    title: 'Непредвиденная ошибка',
    description: error instanceof Error ? error.message : 'Не удалось загрузить данные.',
  };
}

export function ErrorState({
  error,
  onRetry,
  compact = false,
  extra,
}: {
  error: unknown;
  onRetry?: () => void;
  compact?: boolean;
  extra?: ReactNode;
}): JSX.Element {
  const copy = describeError(error);
  const code = error instanceof ApiError && !error.isNetworkError ? error.code || error.status : null;

  return (
    <div
      className={[styles.error, compact ? styles.compact : ''].filter(Boolean).join(' ')}
      role="alert"
    >
      <span className={styles.errorIcon} aria-hidden="true">
        <Icon name={copy.icon} size={22} />
      </span>
      <div className={styles.errorBody}>
        <p className={styles.errorTitle}>
          {copy.title}
          {code !== null && <span className={styles.errorCode}>{code}</span>}
        </p>
        <p className={styles.errorText}>{copy.description}</p>
        {extra}
      </div>
      {onRetry && (
        <button type="button" className="btn btn--sm" onClick={onRetry}>
          <Icon name="refresh" size={14} />
          Повторить
        </button>
      )}
    </div>
  );
}

/**
 * Явное офлайн-состояние вместо бесконечного спиннера: объясняет причину и
 * даёт кнопку повтора. Кнопка активна, когда браузер снова в сети (компонент
 * перерисуется по событию `online`).
 */
export function OfflineState({
  onRetry,
  compact = false,
}: {
  onRetry?: () => void;
  compact?: boolean;
}): JSX.Element {
  return (
    <div className={[styles.empty, compact ? styles.compact : ''].filter(Boolean).join(' ')} role="status">
      <span className={styles.emptyIcon} aria-hidden="true">
        <Icon name="activity" size={22} />
      </span>
      <p className={styles.emptyTitle}>Нет подключения к сети</p>
      <p className={styles.emptyText}>
        Данные не загружены. Проверьте Wi‑Fi или кабель — после восстановления связи нажмите
        «Повторить», чтобы обновить экран.
      </p>
      {onRetry && (
        <button type="button" className="btn btn--sm" onClick={onRetry}>
          <Icon name="refresh" size={14} />
          Повторить
        </button>
      )}
    </div>
  );
}

/** Ошибка конкретного поля формы (400 VALIDATION_ERROR). */
export function FieldError({ message }: { message?: string | null }): JSX.Element | null {
  if (!message) return null;
  return (
    <span className="field__error" role="alert">
      <Icon name="alert" size={12} />
      {message}
    </span>
  );
}
