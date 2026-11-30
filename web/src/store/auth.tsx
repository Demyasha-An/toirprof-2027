/**
 * Состояние аутентификации: токен, профиль, срок жизни, вход/выход.
 * Токен и профиль хранятся в localStorage (без refresh-flow — см. CONTRACT §1).
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import { useNavigate } from 'react-router-dom';

import { setAuthToken, setUnauthorizedHandler } from '@/api/client';
import { auth as authApi } from '@/api/endpoints';
import type { UserMe } from '@/api/types';
import { pushToast } from '@/store/ui';

const STORAGE_KEY = 'toirprof.auth';

interface Session {
  token: string;
  expiresAt: number;
  user: UserMe;
}

interface AuthContextValue {
  token: string | null;
  user: UserMe | null;
  expiresAt: number | null;
  isAuthenticated: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: (reason?: string) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function readSession(): Session | null {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<Session>;
    if (!parsed.token || !parsed.user || typeof parsed.expiresAt !== 'number') return null;
    if (parsed.expiresAt <= Date.now()) return null;
    return parsed as Session;
  } catch (error) {
    console.warn('[auth] не удалось прочитать сохранённую сессию', error);
    return null;
  }
}

function writeSession(session: Session | null): void {
  try {
    if (session) {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
    } else {
      window.localStorage.removeItem(STORAGE_KEY);
    }
  } catch (error) {
    console.warn('[auth] не удалось сохранить сессию', error);
  }
}

export function AuthProvider({ children }: { children: ReactNode }): JSX.Element {
  const navigate = useNavigate();
  const [session, setSession] = useState<Session | null>(() => {
    const stored = readSession();
    setAuthToken(stored?.token ?? null);
    return stored;
  });
  const sessionRef = useRef(session);
  sessionRef.current = session;
  const expiryTimer = useRef<number | null>(null);

  const logout = useCallback(
    (reason?: string) => {
      setAuthToken(null);
      writeSession(null);
      setSession(null);
      if (reason) {
        pushToast({ kind: 'info', title: 'Выход из системы', description: reason });
      }
      navigate('/login', { replace: true });
    },
    [navigate],
  );

  // Глобальная реакция на 401 из любого запроса.
  useEffect(() => {
    setUnauthorizedHandler(() => {
      if (sessionRef.current) {
        logout('Сессия истекла — требуется повторный вход.');
      } else {
        navigate('/login', { replace: true });
      }
    });
    return () => setUnauthorizedHandler(null);
  }, [logout, navigate]);

  // Упреждающий выход по сроку жизни JWT (серверного refresh нет).
  useEffect(() => {
    if (expiryTimer.current !== null) window.clearTimeout(expiryTimer.current);
    if (!session) return;
    const msLeft = session.expiresAt - Date.now();
    if (msLeft <= 0) {
      logout('Срок действия сессии истёк.');
      return;
    }
    expiryTimer.current = window.setTimeout(
      () => logout('Срок действия сессии истёк — войдите заново.'),
      Math.min(msLeft, 2 ** 31 - 1),
    );
    return () => {
      if (expiryTimer.current !== null) window.clearTimeout(expiryTimer.current);
    };
  }, [session, logout]);

  // Синхронизация между вкладками (выход в одной — выход везде).
  useEffect(() => {
    const onStorage = (event: StorageEvent) => {
      if (event.key !== STORAGE_KEY) return;
      const next = readSession();
      setAuthToken(next?.token ?? null);
      setSession(next);
      if (!next) navigate('/login', { replace: true });
    };
    window.addEventListener('storage', onStorage);
    return () => window.removeEventListener('storage', onStorage);
  }, [navigate]);

  const login = useCallback(async (email: string, password: string) => {
    const response = await authApi.login(email, password);
    const next: Session = {
      token: response.accessToken,
      expiresAt: Date.now() + response.expiresIn * 1000,
      user: response.user,
    };
    setAuthToken(next.token);
    writeSession(next);
    setSession(next);
    pushToast({ kind: 'success', title: 'Вход выполнен', description: response.user.fullName });
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      token: session?.token ?? null,
      user: session?.user ?? null,
      expiresAt: session?.expiresAt ?? null,
      isAuthenticated: Boolean(session?.token),
      login,
      logout,
    }),
    [session, login, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth использован вне AuthProvider');
  return context;
}

/** Роли, которым доступен экран «Пользователи» (совпадает с RBAC API). */
export function isAdmin(user: UserMe | null): boolean {
  return user?.role === 'admin';
}

/** Может ли роль писать в оборудование/заявки (admin/engineer/master). */
export function canWriteOperations(user: UserMe | null): boolean {
  return user?.role === 'admin' || user?.role === 'engineer' || user?.role === 'master';
}
