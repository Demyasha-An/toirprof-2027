import { QueryClientProvider } from '@tanstack/react-query';
import { Suspense, type ReactNode } from 'react';
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom';

import { Shell } from '@/components/layout/Shell';
import { lazyPage } from '@/components/ui/LazyRoute';
import { PageLoader } from '@/components/ui/PageLoader';
import { queryClient } from '@/api/queryClient';
import { AuthProvider, useAuth } from '@/store/auth';

const LoginPage = lazyPage(() => import('@/pages/Login').then((module) => ({ default: module.LoginPage })));
const DashboardPage = lazyPage(() => import('@/pages/Dashboard').then((module) => ({ default: module.DashboardPage })));
const AnalyticsPage = lazyPage(() => import('@/pages/Analytics').then((module) => ({ default: module.AnalyticsPage })));
const WorkOrdersPage = lazyPage(() => import('@/pages/WorkOrders').then((module) => ({ default: module.WorkOrdersPage })));
const EquipmentPage = lazyPage(() => import('@/pages/Equipment').then((module) => ({ default: module.EquipmentPage })));
const SchedulePage = lazyPage(() => import('@/pages/Schedule').then((module) => ({ default: module.SchedulePage })));
const ReferencesPage = lazyPage(() => import('@/pages/References').then((module) => ({ default: module.ReferencesPage })));
const ReportsPage = lazyPage(() => import('@/pages/Reports').then((module) => ({ default: module.ReportsPage })));
const UsersPage = lazyPage(() => import('@/pages/Users').then((module) => ({ default: module.UsersPage })));
const NotFoundPage = lazyPage(() => import('@/pages/NotFound').then((module) => ({ default: module.NotFoundPage })));

/** Приватный маршрут: без токена — на экран входа с запоминанием адреса. */
function RequireAuth({ children }: { children: ReactNode }): JSX.Element {
  const { isAuthenticated } = useAuth();
  const location = useLocation();

  if (!isAuthenticated) {
    return (
      <Navigate to="/login" replace state={{ from: `${location.pathname}${location.search}` }} />
    );
  }
  return <>{children}</>;
}

export default function App(): JSX.Element {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AuthProvider>
          <Suspense fallback={<PageLoader label="Загрузка приложения…" />}>
            <Routes>
              <Route path="/login" element={<LoginPage />} />

              <Route
                path="/"
                element={
                  <RequireAuth>
                    <Shell />
                  </RequireAuth>
                }
              >
                <Route index element={<DashboardPage />} />
                <Route path="analytics" element={<AnalyticsPage />} />
                <Route path="work-orders" element={<WorkOrdersPage />} />
                <Route path="equipment" element={<EquipmentPage />} />
                <Route path="schedule" element={<SchedulePage />} />
                <Route path="references" element={<ReferencesPage />} />
                <Route path="reports" element={<ReportsPage />} />
                <Route path="users" element={<UsersPage />} />
                <Route path="*" element={<NotFoundPage />} />
              </Route>

              <Route path="*" element={<NotFoundPage />} />
            </Routes>
          </Suspense>
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
