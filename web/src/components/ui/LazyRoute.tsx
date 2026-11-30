/**
 * Ленивая загрузка маршрута без «generic crash»: сбой скачивания chunk
 * (обновилась версия приложения, пропала сеть) показывается понятным экраном
 * с повторной попыткой. React.lazy в такой ситуации пробрасывает ошибку в
 * ErrorBoundary, поэтому здесь загрузка обрабатывается явно.
 */

import { useEffect, useState, type ComponentType } from 'react';

import { isChunkLoadError, useOnlineStatus } from '@/lib/network';

import { Icon } from './Icon';
import { PageLoader } from './PageLoader';

import styles from './LazyRoute.module.css';

type PageModule = { default: ComponentType<Record<string, never>> };

type LoadState =
  | { status: 'loading' }
  | { status: 'ready'; Component: ComponentType<Record<string, never>> }
  | { status: 'error'; error: unknown };

/** Экран сбоя загрузки раздела: понятный текст, «Повторить» и перезагрузка. */
export function ChunkLoadFallback({
  error,
  onRetry,
}: {
  error?: unknown;
  onRetry: () => void;
}): JSX.Element {
  const online = useOnlineStatus();
  const chunkFailure = isChunkLoadError(error);

  return (
    <div className={styles.wrap} role="alert">
      <div className={styles.card}>
        <span className={styles.icon} aria-hidden="true">
          <Icon name={online ? 'alert' : 'activity'} size={26} />
        </span>
        <h1 className={styles.title}>
          {online ? 'Не удалось загрузить раздел' : 'Нет подключения к сети'}
        </h1>
        <p className={styles.text}>
          {!online
            ? 'Код раздела не загрузился: устройство не в сети. Проверьте подключение и повторите попытку.'
            : chunkFailure
              ? 'Браузер не смог скачать код страницы — возможно, приложение обновилось или соединение прервалось. Повторите загрузку; если не поможет — обновите страницу.'
              : 'При загрузке раздела произошла ошибка. Повторите попытку или обновите страницу.'}
        </p>
        {error instanceof Error && error.message && (
          <pre className={styles.details}>{error.message}</pre>
        )}
        <div className={styles.actions}>
          <button type="button" className="btn btn--primary" onClick={onRetry}>
            <Icon name="refresh" size={15} />
            Повторить
          </button>
          <button type="button" className="btn" onClick={() => window.location.reload()}>
            Обновить страницу
          </button>
        </div>
      </div>
    </div>
  );
}

/**
 * Замена React.lazy для страниц: повторяет импорт по кнопке и кэширует
 * успешно загруженный модуль между переходами.
 */
export function lazyPage(loader: () => Promise<PageModule>): ComponentType {
  let cached: ComponentType<Record<string, never>> | null = null;

  return function LazyPage(): JSX.Element {
    const [state, setState] = useState<LoadState>(
      cached ? { status: 'ready', Component: cached } : { status: 'loading' },
    );
    const [attempt, setAttempt] = useState(0);

    useEffect(() => {
      if (cached) {
        setState({ status: 'ready', Component: cached });
        return;
      }

      let active = true;
      setState({ status: 'loading' });

      loader()
        .then((module) => {
          if (!active) return;
          cached = module.default;
          setState({ status: 'ready', Component: module.default });
        })
        .catch((error: unknown) => {
          if (active) setState({ status: 'error', error });
        });

      return () => {
        active = false;
      };
    }, [attempt]);

    if (state.status === 'loading') {
      return <PageLoader label="Загрузка раздела…" />;
    }

    if (state.status === 'error') {
      return (
        <ChunkLoadFallback
          error={state.error}
          onRetry={() => setAttempt((value) => value + 1)}
        />
      );
    }

    const Page = state.Component;
    return <Page />;
  };
}
