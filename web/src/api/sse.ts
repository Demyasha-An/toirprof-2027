/**
 * SSE-клиент реального времени ТОиР-Проф.
 *
 * Требования критерия: поток обновлений + автоматическое переподключение с
 * экспоненциальной задержкой 1 → 2 → 5 → 10 → 30 с + индикатор состояния.
 *
 * Серверный эндпоинт `GET /api/dashboard/events` пока в разработке (см.
 * api/CONTRACT.md §6.6). Клиент рассчитан на него и работает «вперёд»:
 * пока поток недоступен, интерфейс переходит в резервный режим — тот же
 * индикатор показывает «опрос по таймеру», а данные обновляются каждые 60 с.
 * Как только API начнёт отдавать text/event-stream, события подхватятся без
 * изменений в коде клиента.
 */

export type LiveStatus = 'idle' | 'connecting' | 'open' | 'reconnecting' | 'polling' | 'offline';

export interface LiveEvent {
  type: string;
  data: unknown;
  receivedAt: string;
}

/** Задержки переподключения, мс: 1 → 2 → 5 → 10 → 30 (далее 30). */
export const RECONNECT_DELAYS_MS = [1000, 2000, 5000, 10000, 30000] as const;

/** Имена событий протокола (ARCHITECTURE.md §6). */
export const LIVE_EVENT_TYPES = [
  'work_order.created',
  'work_order.status_changed',
  'equipment.status_changed',
  'schedule.updated',
  'material.low_stock',
  'dashboard.ping',
  'ping',
] as const;

export type LiveEventType = (typeof LIVE_EVENT_TYPES)[number];

interface LiveClientOptions {
  url: string;
  token: string | null;
  onEvent: (event: LiveEvent) => void;
  onStatus: (status: LiveStatus, detail?: string) => void;
  onLog?: (message: string, context?: unknown) => void;
}

export class LiveClient {
  private source: EventSource | null = null;
  private attempt = 0;
  private reconnectTimer: number | null = null;
  private stopped = true;

  constructor(private readonly options: LiveClientOptions) {}

  start(): void {
    if (!this.stopped) return;
    this.stopped = false;
    this.attempt = 0;
    this.connect();
  }

  stop(): void {
    this.stopped = true;
    this.clearTimer();
    this.closeSource();
    this.options.onStatus('idle');
  }

  /** Немедленная попытка переподключения по кнопке «Повторить». */
  retry(): void {
    if (this.stopped) {
      this.start();
      return;
    }
    this.clearTimer();
    this.closeSource();
    this.attempt = 0;
    this.connect();
  }

  get isRunning(): boolean {
    return !this.stopped;
  }

  private connect(): void {
    if (this.stopped) return;
    const { url, token, onLog } = this.options;

    this.closeSource();
    this.options.onStatus(this.attempt === 0 ? 'connecting' : 'reconnecting');

    // EventSource не умеет заголовки — токен передаётся query-параметром.
    const target = new URL(url, window.location.origin);
    if (token) target.searchParams.set('token', token);
    target.searchParams.set('_', String(Date.now()));

    try {
      const source = new EventSource(target.toString());
      this.source = source;

      source.onopen = () => {
        this.attempt = 0;
        this.options.onStatus('open');
        onLog?.('SSE-соединение установлено', { url: target.pathname });
      };

      source.onerror = () => {
        const failedAttempt = this.attempt + 1;
        onLog?.('SSE-соединение потеряно', { attempt: failedAttempt, readyState: source.readyState });
        this.closeSource();
        // Две неудачные попытки → работаем на резервном опросе, но продолжаем
        // переподключаться в фоне (сервер может подняться позже).
        this.options.onStatus(
          this.attempt >= 1 ? 'polling' : 'reconnecting',
          'Поток событий недоступен — данные обновляются по таймеру (60 с)',
        );
        this.scheduleReconnect();
      };

      source.onmessage = (event) => this.handleMessage('message', event.data);

      for (const type of LIVE_EVENT_TYPES) {
        source.addEventListener(type, (event) => {
          if (event instanceof MessageEvent) this.handleMessage(type, event.data);
        });
      }
    } catch (error) {
      onLog?.('Не удалось создать EventSource', error);
      this.options.onStatus('polling', 'Поток событий недоступен — данные обновляются по таймеру');
      this.scheduleReconnect();
    }
  }

  private handleMessage(type: string, raw: string): void {
    let data: unknown = raw;
    try {
      data = raw ? (JSON.parse(raw) as unknown) : null;
    } catch {
      // Оставляем строку — событие всё равно полезно для инвалидации.
    }
    this.options.onEvent({ type, data, receivedAt: new Date().toISOString() });
  }

  private scheduleReconnect(): void {
    if (this.stopped) return;
    this.clearTimer();
    const delay = RECONNECT_DELAYS_MS[Math.min(this.attempt, RECONNECT_DELAYS_MS.length - 1)];
    this.attempt += 1;
    this.options.onLog?.(`Переподключение SSE через ${delay / 1000} с`, {
      attempt: this.attempt,
    });
    this.reconnectTimer = window.setTimeout(() => this.connect(), delay);
  }

  private closeSource(): void {
    if (this.source) {
      this.source.onopen = null;
      this.source.onerror = null;
      this.source.onmessage = null;
      this.source.close();
      this.source = null;
    }
  }

  private clearTimer(): void {
    if (this.reconnectTimer !== null) {
      window.clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }
}

/** Человекочитаемая подпись состояния соединения. */
export function liveStatusLabel(status: LiveStatus): string {
  switch (status) {
    case 'open':
      return 'Реальное время';
    case 'connecting':
      return 'Подключение…';
    case 'reconnecting':
      return 'Переподключение…';
    case 'polling':
      return 'Резервный опрос';
    case 'offline':
      return 'Нет связи';
    case 'idle':
    default:
      return 'Не подключено';
  }
}
