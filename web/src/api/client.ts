/**
 * HTTP-клиент REST API ТОиР-Проф.
 *
 * Обязанности:
 *  - единый конверт `{success, data, message, error_code}` → данные или ApiError;
 *  - человекочитаемые сообщения для 400/401/403/404/409/429/500;
 *  - разбор ошибок валидации (`data.errors[]`) для подсветки полей;
 *  - JWT в заголовке Authorization, централизованная реакция на 401;
 *  - таймаут, отмена запроса, структурированное логирование в консоль.
 */

import type { Envelope, QueryParams, ValidationErrorData } from './types';

/** Базовый URL API. Пусто — тот же origin (dev-прокси Vite / nginx). */
const API_BASE = (import.meta.env.VITE_API_URL ?? '').replace(/\/+$/, '');
const DEFAULT_TIMEOUT_MS = 15_000;

/** Абсолютный URL эндпоинта API (для ссылок на файлы и SSE). */
export function resolveApiUrl(path: string): string {
  const origin = typeof window === 'undefined' ? 'http://localhost' : window.location.origin;
  return new URL(`${API_BASE}${path}`, origin).toString();
}

export interface ApiFieldError {
  field: string;
  message: string;
}

export interface ApiRequestInfo {
  method: string;
  path: string;
  body?: unknown;
}

/** Ошибка запроса к API: HTTP-статус, код конверта, ошибки полей. */
export class ApiError extends Error {
  override readonly name = 'ApiError';
  readonly status: number;
  readonly code: string;
  readonly fieldErrors: ApiFieldError[];
  readonly payload: unknown;
  readonly request: ApiRequestInfo;
  readonly isNetworkError: boolean;

  constructor(init: {
    status: number;
    code: string;
    message: string;
    fieldErrors?: ApiFieldError[];
    payload?: unknown;
    request: ApiRequestInfo;
    isNetworkError?: boolean;
  }) {
    super(init.message);
    this.status = init.status;
    this.code = init.code;
    this.fieldErrors = init.fieldErrors ?? [];
    this.payload = init.payload ?? null;
    this.request = init.request;
    this.isNetworkError = init.isNetworkError ?? init.status === 0;
  }

  /** Короткий заголовок для тоста/баннера. */
  get title(): string {
    if (this.isNetworkError) return 'Нет связи с сервером';
    if (this.status === 400) return 'Некорректные данные';
    if (this.status === 401) return 'Требуется вход';
    if (this.status === 403) return 'Доступ запрещён';
    if (this.status === 404) return 'Не найдено';
    if (this.status === 409) return 'Конфликт данных';
    if (this.status === 410) return 'Срок действия истёк';
    if (this.status === 429) return 'Слишком много запросов';
    if (this.status === 502 || this.status === 503 || this.status === 504) {
      return 'Сервис недоступен';
    }
    if (this.status >= 500) return 'Ошибка сервера';
    return 'Ошибка запроса';
  }
}

export function isApiError(error: unknown): error is ApiError {
  return error instanceof ApiError;
}

/** Понятный пользователю текст ошибки (fallback, если сервер молчит). */
function humanize(status: number, _code: string, message: string | null): string {
  const looksLikeHtml = Boolean(message && /<\s*(?:!doctype|html|head|body)/i.test(message));
  if (message && message.trim().length > 0 && !(status >= 500 && looksLikeHtml)) return message;
  switch (status) {
    case 0:
      return 'Не удалось связаться с сервером. Проверьте подключение к сети и повторите попытку.';
    case 400:
      return 'Проверьте правильность заполнения полей.';
    case 401:
      return 'Сессия истекла — войдите в систему заново.';
    case 403:
      return 'Недостаточно прав для выполнения этой операции.';
    case 404:
      return 'Запись не найдена: возможно, её удалили или изменили.';
    case 409:
      return 'Операция невозможна: данные конфликтуют с текущим состоянием объекта.';
    case 410:
      return 'Срок действия ссылки истёк — сформируйте отчёт заново.';
    case 429:
      return 'Превышен предел частоты запросов. Повторите через минуту.';
    case 502:
      return 'Шлюз API не получил ответ от вышестоящего сервиса. Повторите попытку позже.';
    case 503:
      return 'Сервис временно недоступен (503): идут работы или перегружен upstream. Повторите попытку позже.';
    case 504:
      return 'Вышестоящий сервис не ответил вовремя (504). Повторите попытку позже.';
    case 500:
      return 'Внутренняя ошибка API (500). Детали записаны в журнал сервера.';
    default:
      return 'Внутренняя ошибка сервера. Детали записаны в журнал.';
  }
}

/** Достаёт ошибки полей из тела 400 (и из текста «Поле 'x': …»). */
function extractFieldErrors(payload: unknown, message: string | null): ApiFieldError[] {
  if (payload && typeof payload === 'object') {
    const data = payload as ValidationErrorData;
    if (Array.isArray(data.errors) && data.errors.length > 0) {
      return data.errors
        .filter(
          (item): item is { field: string; message: string } =>
            typeof item?.field === 'string' && typeof item?.message === 'string',
        )
        .map((item) => ({ field: item.field, message: item.message }));
    }
    if (typeof data.field === 'string' && data.field.length > 0) {
      return [{ field: data.field, message: message ?? 'Некорректное значение' }];
    }
  }
  // Сервер иногда отдаёт только общее сообщение вида «Поле 'plannedEnd': …».
  const match = /Поле '([^']+)':\s*(.+)$/.exec(message ?? '');
  if (match) return [{ field: match[1], message: match[2] }];
  return [];
}

/** Структурированный лог ошибки: тип, стек, параметры запроса, ответ. */
export function logApiFailure(error: ApiError): void {
  console.error('[api] ошибка запроса', {
    type: error.isNetworkError ? 'network' : 'http',
    status: error.status,
    code: error.code,
    method: error.request.method,
    path: error.request.path,
    requestBody: error.request.body ?? null,
    message: error.message,
    fieldErrors: error.fieldErrors,
    payload: error.payload,
    stack: error.stack,
  });
}

// ---------------------------------------------------------------------------
// Состояние авторизации
// ---------------------------------------------------------------------------

let authToken: string | null = null;
let unauthorizedHandler: (() => void) | null = null;

/** Токен выставляет store/auth после логина и восстановления сессии. */
export function setAuthToken(token: string | null): void {
  authToken = token;
}

export function getAuthToken(): string | null {
  return authToken;
}

/** Реакция на 401 в любом запросе: разлогин + переход на экран входа. */
export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

// ---------------------------------------------------------------------------
// Транспорт
// ---------------------------------------------------------------------------

function buildUrl(path: string, query?: QueryParams): string {
  const origin = typeof window === 'undefined' ? 'http://localhost' : window.location.origin;
  const url = new URL(`${API_BASE}${path}`, origin);
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value === undefined || value === null || value === '') continue;
      url.searchParams.set(key, String(value));
    }
  }
  return url.toString();
}

function parseBody(text: string): unknown {
  if (!text) return null;
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return text;
  }
}

function toFieldErrors(payload: unknown, fallback: string): ApiFieldError[] {
  if (payload && typeof payload === 'object' && 'data' in payload) {
    const envelope = payload as { data?: unknown };
    return extractFieldErrors(envelope.data, fallback);
  }
  return [];
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  body?: unknown;
  query?: QueryParams;
  signal?: AbortSignal;
  timeoutMs?: number;
  /** Не отправлять Authorization (логин, health). */
  anonymous?: boolean;
  /** Не вызывать глобальный обработчик 401 (логин). */
  skipUnauthorizedHandler?: boolean;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const {
    method = 'GET',
    body,
    query,
    signal,
    timeoutMs = DEFAULT_TIMEOUT_MS,
    anonymous = false,
    skipUnauthorizedHandler = false,
  } = options;

  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(new Error('timeout')), timeoutMs);
  const onAbort = () => controller.abort(signal?.reason);
  signal?.addEventListener('abort', onAbort, { once: true });

  const headers: Record<string, string> = { Accept: 'application/json' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (!anonymous && authToken) headers.Authorization = `Bearer ${authToken}`;

  const requestInfo: ApiRequestInfo = { method, path, body };

  try {
    const response = await fetch(buildUrl(path, query), {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
    });

    const text = await response.text();
    const payload = parseBody(text);

    if (payload && typeof payload === 'object' && 'success' in payload) {
      const envelope = payload as Envelope<T>;
      if (envelope.success) {
        return envelope.data as T;
      }
      const error = new ApiError({
        status: response.status,
        code: envelope.error_code ?? `HTTP_${response.status}`,
        message: humanize(response.status, envelope.error_code ?? '', envelope.message),
        fieldErrors: extractFieldErrors(envelope.data, envelope.message),
        payload: envelope.data,
        request: requestInfo,
      });
      logApiFailure(error);
      if (response.status === 401 && !skipUnauthorizedHandler) unauthorizedHandler?.();
      throw error;
    }

    if (!response.ok) {
      const message = typeof payload === 'string' ? payload.slice(0, 300) : null;
      const error = new ApiError({
        status: response.status,
        code: `HTTP_${response.status}`,
        message: humanize(response.status, `HTTP_${response.status}`, message),
        fieldErrors: toFieldErrors(payload, message ?? ''),
        payload,
        request: requestInfo,
      });
      logApiFailure(error);
      if (response.status === 401 && !skipUnauthorizedHandler) unauthorizedHandler?.();
      throw error;
    }

    // Успешный ответ без конверта (на случай нестандартного эндпоинта).
    return payload as T;
  } catch (caught) {
    if (caught instanceof ApiError) throw caught;

    const aborted = controller.signal.aborted;
    const timedOut = aborted && !(signal?.aborted ?? false);
    const error = new ApiError({
      status: 0,
      code: timedOut ? 'TIMEOUT' : 'NETWORK_ERROR',
      message: timedOut
        ? 'Сервер не ответил за 15 секунд. Проверьте соединение и повторите попытку.'
        : 'Не удалось связаться с сервером. Проверьте сетевое подключение.',
      request: requestInfo,
      isNetworkError: true,
    });
    error.stack = `${error.stack ?? ''}\ncause: ${caught instanceof Error ? caught.message : String(caught)}`;
    logApiFailure(error);
    throw error;
  } finally {
    window.clearTimeout(timeout);
    signal?.removeEventListener('abort', onAbort);
  }
}

export const http = {
  get: <T>(path: string, options?: Omit<RequestOptions, 'method' | 'body'>) =>
    request<T>(path, { ...options, method: 'GET' }),
  post: <T>(path: string, body?: unknown, options?: Omit<RequestOptions, 'method' | 'body'>) =>
    request<T>(path, { ...options, method: 'POST', body }),
  put: <T>(path: string, body?: unknown, options?: Omit<RequestOptions, 'method' | 'body'>) =>
    request<T>(path, { ...options, method: 'PUT', body }),
  patch: <T>(path: string, body?: unknown, options?: Omit<RequestOptions, 'method' | 'body'>) =>
    request<T>(path, { ...options, method: 'PATCH', body }),
  delete: <T>(path: string, options?: Omit<RequestOptions, 'method' | 'body'>) =>
    request<T>(path, { ...options, method: 'DELETE' }),
};

/** Сообщение для тоста по любой ошибке. */
export function errorToToast(error: unknown): { title: string; description: string } {
  if (error instanceof ApiError) {
    return { title: error.title, description: error.message };
  }
  if (error instanceof Error) {
    return { title: 'Непредвиденная ошибка', description: error.message };
  }
  return { title: 'Непредвиденная ошибка', description: String(error) };
}
