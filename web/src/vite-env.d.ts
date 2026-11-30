/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Базовый URL REST API; пусто — тот же origin. */
  readonly VITE_API_URL?: string;
  /** Куда dev-сервер проксирует /api. */
  readonly VITE_API_PROXY?: string;
  /** Путь SSE-потока (по умолчанию /api/dashboard/events). */
  readonly VITE_SSE_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
