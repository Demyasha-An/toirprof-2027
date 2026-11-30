/**
 * UI-состояние приложения: свёрнутость меню, тосты, статус real-time канала.
 * Реализовано как маленький внешний store (useSyncExternalStore) — тосты можно
 * показывать из любого места, включая обработчик 401 вне React-дерева.
 */

import { useSyncExternalStore } from 'react';

import type { LiveStatus } from '@/api/sse';

export type ToastKind = 'success' | 'error' | 'warning' | 'info';

export interface ToastItem {
  id: number;
  kind: ToastKind;
  title: string;
  description?: string;
  ttl: number;
}

export interface UiState {
  collapsed: boolean;
  liveStatus: LiveStatus;
  liveDetail: string | null;
  lastEventAt: string | null;
  toasts: ToastItem[];
}

const COLLAPSE_KEY = 'toirprof.ui.sidebarCollapsed';
const MAX_TOASTS = 4;

function readCollapsed(): boolean {
  try {
    const raw = window.localStorage.getItem(COLLAPSE_KEY);
    if (raw !== null) return raw === '1';
  } catch {
    // приватный режим — не критично
  }
  return window.innerWidth < 1180;
}

let state: UiState = {
  collapsed: readCollapsed(),
  liveStatus: 'idle',
  liveDetail: null,
  lastEventAt: null,
  toasts: [],
};

const listeners = new Set<() => void>();
let toastSeq = 0;

function emit(): void {
  for (const listener of listeners) listener();
}

function setState(patch: Partial<UiState>): void {
  state = { ...state, ...patch };
  emit();
}

export function subscribeUi(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function getUiState(): UiState {
  return state;
}

export function useUi<T>(selector: (snapshot: UiState) => T): T {
  return useSyncExternalStore(
    subscribeUi,
    () => selector(state),
    () => selector(state),
  );
}

export function useToasts(): ToastItem[] {
  return useUi((snapshot) => snapshot.toasts);
}

export function useSidebarCollapsed(): boolean {
  return useUi((snapshot) => snapshot.collapsed);
}

export function useLiveStatus(): { status: LiveStatus; detail: string | null } {
  const status = useUi((snapshot) => snapshot.liveStatus);
  const detail = useUi((snapshot) => snapshot.liveDetail);
  return { status, detail };
}

// ------------------------------- Меню --------------------------------------

export function setSidebarCollapsed(collapsed: boolean): void {
  try {
    window.localStorage.setItem(COLLAPSE_KEY, collapsed ? '1' : '0');
  } catch {
    // игнорируем недоступность localStorage
  }
  setState({ collapsed });
}

export function toggleSidebar(): void {
  setSidebarCollapsed(!state.collapsed);
}

// ------------------------------- Тосты -------------------------------------

export interface ToastInput {
  kind: ToastKind;
  title: string;
  description?: string;
  ttl?: number;
}

export function pushToast(input: ToastInput): number {
  const id = ++toastSeq;
  const item: ToastItem = {
    id,
    kind: input.kind,
    title: input.title,
    description: input.description,
    ttl: input.ttl ?? (input.kind === 'error' ? 7000 : 4500),
  };
  const next = [...state.toasts, item].slice(-MAX_TOASTS);
  setState({ toasts: next });
  window.setTimeout(() => dismissToast(id), item.ttl);
  return id;
}

export function dismissToast(id: number): void {
  if (!state.toasts.some((toast) => toast.id === id)) return;
  setState({ toasts: state.toasts.filter((toast) => toast.id !== id) });
}

export const toast = {
  success: (title: string, description?: string) =>
    pushToast({ kind: 'success', title, description }),
  error: (title: string, description?: string) =>
    pushToast({ kind: 'error', title, description }),
  warning: (title: string, description?: string) =>
    pushToast({ kind: 'warning', title, description }),
  info: (title: string, description?: string) =>
    pushToast({ kind: 'info', title, description }),
};

// ---------------------------- Real-time статус -----------------------------

export function setLiveStatus(status: LiveStatus, detail?: string | null): void {
  setState({ liveStatus: status, liveDetail: detail ?? null });
}

export function noteLiveEvent(): void {
  setState({ lastEventAt: new Date().toISOString() });
}
