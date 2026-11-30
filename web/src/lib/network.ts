/**
 * Сетевое состояние и классификация сбоев: важно различать «нет интернета»,
 * «недоступен API/шлюз» и «сервер ответил 500», чтобы показывать разные
 * сообщения и не оставлять бесконечный спиннер.
 */

import { useEffect, useState } from 'react';

import { ApiError } from '@/api/client';

/** Браузер сообщает, что сети нет (в тестах/SSR безопасно). */
export function isBrowserOffline(): boolean {
  return typeof navigator !== 'undefined' && navigator.onLine === false;
}

/** React-хук: true — сеть доступна; обновляется по событиям online/offline. */
export function useOnlineStatus(): boolean {
  const [online, setOnline] = useState<boolean>(() => !isBrowserOffline());

  useEffect(() => {
    const handleOnline = () => setOnline(true);
    const handleOffline = () => setOnline(false);
    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);
    setOnline(!isBrowserOffline());
    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
    };
  }, []);

  return online;
}

export type FailureKind = 'offline' | 'upstream' | 'server' | 'client' | 'unknown';

/**
 * Классификация ошибки для UI:
 *  - offline  — браузер без сети (status 0 при navigator.onLine === false);
 *  - upstream — прокси/шлюз не получил ответ (502/503/504) либо API не отвечает;
 *  - server   — API ответил 500+ (внутренняя ошибка сервиса);
 *  - client   — 4xx (валидация, права, не найдено);
 *  - unknown  — не ApiError.
 */
export function classifyFailure(error: unknown, online = !isBrowserOffline()): FailureKind {
  if (!(error instanceof ApiError)) return 'unknown';
  if (error.isNetworkError) return online ? 'upstream' : 'offline';
  if (error.status === 502 || error.status === 503 || error.status === 504) return 'upstream';
  if (error.status >= 500) return 'server';
  if (error.status >= 400) return 'client';
  return 'unknown';
}

export function isOfflineFailure(error: unknown, online = !isBrowserOffline()): boolean {
  return classifyFailure(error, online) === 'offline';
}

const CHUNK_ERROR_PATTERNS: RegExp[] = [
  /failed to fetch dynamically imported module/i,
  /error loading dynamically imported module/i,
  /importing a module script failed/i,
  /loading chunk [\w-]+ failed/i,
  /chunkloaderror/i,
  /dynamically imported module/i,
];

/**
 * Похоже ли на сбой загрузки lazy-chunk (обновление версии приложения,
 * оборванная сеть). React ErrorBoundary должен показать «Повторить», а не
 * generic crash.
 */
export function isChunkLoadError(error: unknown): boolean {
  if (!error) return false;
  const name = error instanceof Error ? error.name : '';
  const message = error instanceof Error ? error.message : String(error);
  const haystack = `${name}: ${message}`;
  return CHUNK_ERROR_PATTERNS.some((pattern) => pattern.test(haystack));
}
