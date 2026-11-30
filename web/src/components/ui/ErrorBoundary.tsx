import { Component, type ErrorInfo, type ReactNode } from 'react';

import { isChunkLoadError } from '@/lib/network';

import { Icon } from './Icon';
import { ChunkLoadFallback } from './LazyRoute';

import styles from './ErrorBoundary.module.css';

interface Props {
  children: ReactNode;
  /** Сброс состояния границы (например, при смене маршрута). */
  resetKey?: string;
}

interface State {
  error: Error | null;
  info: ErrorInfo | null;
}

/**
 * Граница ошибок рендера: вместо белого экрана — понятный экран с действиями.
 * Ошибка логируется в консоль вместе со стеком компонентов.
 */
export class ErrorBoundary extends Component<Props, State> {
  override state: State = { error: null, info: null };

  static getDerivedStateFromError(error: Error): Partial<State> {
    return { error };
  }

  override componentDidCatch(error: Error, info: ErrorInfo): void {
    this.setState({ info });
    console.error('[ui] ошибка рендера', {
      type: 'render',
      message: error.message,
      stack: error.stack,
      componentStack: info.componentStack,
    });
  }

  override componentDidUpdate(previous: Props): void {
    if (previous.resetKey !== this.props.resetKey && this.state.error) {
      this.setState({ error: null, info: null });
    }
  }

  private handleReload = (): void => {
    window.location.reload();
  };

  private handleReset = (): void => {
    this.setState({ error: null, info: null });
  };

  override render(): ReactNode {
    const { error } = this.state;
    if (!error) return this.props.children;

    if (isChunkLoadError(error)) {
      return <ChunkLoadFallback error={error} onRetry={this.handleReset} />;
    }

    return (
      <div className={styles.wrap} role="alert">
        <div className={styles.card}>
          <span className={styles.icon} aria-hidden="true">
            <Icon name="alert" size={26} />
          </span>
          <h1 className={styles.title}>Что-то пошло не так</h1>
          <p className={styles.text}>
            Интерфейс столкнулся с непредвиденной ошибкой, но приложение не потеряло данные.
            Попробуйте обновить экран — детали записаны в журнал браузера.
          </p>
          <pre className={styles.details}>{error.message}</pre>
          <div className={styles.actions}>
            <button type="button" className="btn btn--primary" onClick={this.handleReset}>
              <Icon name="refresh" size={15} />
              Попробовать снова
            </button>
            <button type="button" className="btn" onClick={this.handleReload}>
              Перезагрузить страницу
            </button>
          </div>
        </div>
      </div>
    );
  }
}
