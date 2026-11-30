/** Конфигурация кэша TanStack Query: ретраи, инвалидация, разумные TTL. */

import { QueryClient } from '@tanstack/react-query';

import { ApiError } from './client';

/** 4xx (кроме 429) повторять бессмысленно — запрос уже корректен/запрещён. */
function shouldRetry(failureCount: number, error: unknown): boolean {
  if (error instanceof ApiError) {
    if (error.isNetworkError) return failureCount < 2;
    if (error.status === 429) return failureCount < 1;
    if (error.status >= 400 && error.status < 500) return false;
    return failureCount < 1;
  }
  return failureCount < 1;
}

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: shouldRetry,
      retryDelay: (attempt) => Math.min(1000 * 2 ** attempt, 5000),
      staleTime: 30_000,
      gcTime: 5 * 60_000,
      refetchOnWindowFocus: true,
      refetchOnReconnect: true,
    },
    mutations: {
      retry: false,
    },
  },
});
