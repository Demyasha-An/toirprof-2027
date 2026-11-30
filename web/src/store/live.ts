/**
 * Подписка на real-time события (SSE) и связь с кэшем TanStack Query.
 * Статус соединения публикуется в UI-store для индикатора в верхней панели.
 */

import { useQueryClient } from '@tanstack/react-query';
import { useEffect } from 'react';

import { LiveClient } from '@/api/sse';
import { useAuth } from '@/store/auth';
import { noteLiveEvent, pushToast, setLiveStatus } from '@/store/ui';

const SSE_PATH = import.meta.env.VITE_SSE_URL || '/api/dashboard/events';

/** Какие кэши инвалидировать по типу события. */
const EVENT_QUERY_KEYS: Record<string, string[]> = {
  'work_order.created': ['work-orders', 'dashboard', 'analytics'],
  'work_order.status_changed': ['work-orders', 'dashboard', 'analytics', 'schedule'],
  'equipment.status_changed': ['equipment', 'dashboard', 'analytics'],
  'schedule.updated': ['schedule', 'dashboard', 'analytics'],
  'material.low_stock': ['references', 'materials'],
  'dashboard.ping': [],
};

const EVENT_LABELS: Record<string, string> = {
  'work_order.created': 'Создана новая заявка',
  'work_order.status_changed': 'Изменился статус заявки',
  'equipment.status_changed': 'Изменился статус оборудования',
  'schedule.updated': 'Обновлён график ТО',
  'material.low_stock': 'Материал ниже минимального остатка',
};

let activeClient: LiveClient | null = null;

/** Кнопка «переподключиться» для индикатора соединения. */
export function retryLiveConnection(): void {
  activeClient?.retry();
}

export function useLiveUpdates(): void {
  const { token, isAuthenticated } = useAuth();
  const queryClient = useQueryClient();

  useEffect(() => {
    if (!isAuthenticated || !token) {
      setLiveStatus('idle');
      return;
    }

    const client = new LiveClient({
      url: SSE_PATH,
      token,
      onStatus: (status, detail) => setLiveStatus(status, detail),
      onEvent: (event) => {
        if (event.type === 'dashboard.ping' || event.type === 'ping' || event.type === 'message') {
          return;
        }
        noteLiveEvent();
        const keys = EVENT_QUERY_KEYS[event.type];
        if (keys) {
          for (const key of keys) {
            void queryClient.invalidateQueries({ queryKey: [key] });
          }
        }
        const label = EVENT_LABELS[event.type];
        if (label) pushToast({ kind: 'info', title: 'Обновление в реальном времени', description: label });
      },
      onLog: (message, context) => {
        console.info('[sse]', message, context ?? '');
      },
    });

    activeClient = client;
    client.start();

    return () => {
      client.stop();
      if (activeClient === client) activeClient = null;
    };
  }, [token, isAuthenticated, queryClient]);
}
