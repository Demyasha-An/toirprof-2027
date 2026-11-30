import { describe, expect, it } from 'vitest';

import { ApiError } from '@/api/client';
import { classifyFailure, isChunkLoadError } from '@/lib/network';

function apiError(status: number): ApiError {
  return new ApiError({
    status,
    code: status === 0 ? 'NETWORK_ERROR' : `HTTP_${status}`,
    message: 'ошибка',
    request: { method: 'GET', path: '/api/test' },
  });
}

describe('classifyFailure', () => {
  it('различает отсутствие сети и недоступный API', () => {
    expect(classifyFailure(apiError(0), false)).toBe('offline');
    expect(classifyFailure(apiError(0), true)).toBe('upstream');
  });

  it('считает 502/503/504 сбоем upstream, а 500 — ошибкой самого API', () => {
    expect(classifyFailure(apiError(502), true)).toBe('upstream');
    expect(classifyFailure(apiError(503), true)).toBe('upstream');
    expect(classifyFailure(apiError(504), true)).toBe('upstream');
    expect(classifyFailure(apiError(500), true)).toBe('server');
  });

  it('относит 4xx к клиентским ошибкам, а не-ApiError — к неизвестным', () => {
    expect(classifyFailure(apiError(404), true)).toBe('client');
    expect(classifyFailure(new Error('boom'), true)).toBe('unknown');
  });
});

describe('isChunkLoadError', () => {
  it('узнаёт типовые сообщения о сбое загрузки lazy-chunk', () => {
    expect(isChunkLoadError(new Error('Failed to fetch dynamically imported module: /assets/Dashboard.js'))).toBe(true);
    expect(isChunkLoadError(new Error('Importing a module script failed.'))).toBe(true);
    const named = new Error('Loading chunk 42 failed');
    named.name = 'ChunkLoadError';
    expect(isChunkLoadError(named)).toBe(true);
  });

  it('не принимает обычную ошибку рендера за сбой chunk', () => {
    expect(isChunkLoadError(new Error('Cannot read properties of undefined'))).toBe(false);
    expect(isChunkLoadError(null)).toBe(false);
  });
});
