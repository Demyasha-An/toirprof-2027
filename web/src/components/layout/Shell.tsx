import { Suspense, useEffect, useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';

import { ErrorBoundary } from '@/components/ui/ErrorBoundary';
import { Icon } from '@/components/ui/Icon';
import { PageLoader } from '@/components/ui/PageLoader';
import { ToastHost } from '@/components/ui/Toast';
import { useOnlineStatus } from '@/lib/network';
import { useSidebarCollapsed } from '@/store/ui';

import { Breadcrumbs } from './Breadcrumbs';
import { Sidebar } from './Sidebar';
import { Topbar } from './Topbar';

import styles from './Shell.module.css';

/** Индикатор потери сети: приложение не «висит» на спиннере, а объясняет состояние. */
function ConnectionBanner(): JSX.Element | null {
  const online = useOnlineStatus();
  const queryClient = useQueryClient();

  if (online) return null;

  return (
    <div className={styles.offline} role="status" aria-live="polite">
      <Icon name="activity" size={15} />
      <span>
        Нет подключения к сети. Показаны последние загруженные данные — после восстановления
        связи нажмите «Повторить».
      </span>
      <button
        type="button"
        className="btn btn--sm"
        onClick={() => void queryClient.refetchQueries({ type: 'active' })}
      >
        <Icon name="refresh" size={14} />
        Повторить
      </button>
    </div>
  );
}

/** Каркас приложения: меню, верхняя панель, крошки, контент, тосты. */
export function Shell(): JSX.Element {
  const collapsed = useSidebarCollapsed();
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!mobileOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setMobileOpen(false);
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [mobileOpen]);

  return (
    <div className={styles.shell} data-collapsed={collapsed ? 'true' : 'false'}>
      <a className={styles.skip} href="#main-content">
        Перейти к содержимому
      </a>

      <Sidebar
        mobileOpen={mobileOpen}
        onNavigate={() => setMobileOpen(false)}
        onClose={() => setMobileOpen(false)}
      />

      {mobileOpen && (
        <button
          type="button"
          className={styles.backdrop}
          onClick={() => setMobileOpen(false)}
          aria-label="Закрыть меню"
        />
      )}

      <div className={styles.main}>
        <Topbar onOpenMobileNav={() => setMobileOpen(true)} />
        <ConnectionBanner />
        <main id="main-content" className={styles.content} tabIndex={-1}>
          <Breadcrumbs />
          <ErrorBoundary resetKey={location.pathname}>
            <Suspense fallback={<PageLoader />}>
              <Outlet />
            </Suspense>
          </ErrorBoundary>
        </main>
        <footer className={styles.footer}>
          <span>ТОиР-Проф 2027 · веб-клиент (SPA, React + TypeScript)</span>
          <span className={styles.footerMeta}>Данные — REST API · обновление в реальном времени</span>
        </footer>
      </div>

      <ToastHost />
    </div>
  );
}
