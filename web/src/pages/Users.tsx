import { useQuery } from '@tanstack/react-query';
import type { ColumnDef } from '@tanstack/react-table';
import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';

import { ApiError } from '@/api/client';
import { references } from '@/api/endpoints';
import type { UserItem } from '@/api/types';
import { Badge } from '@/components/ui/Badge';
import { DataTable } from '@/components/ui/DataTable';
import { ErrorState } from '@/components/ui/Feedback';
import { Icon } from '@/components/ui/Icon';
import { ROLE_LABELS } from '@/lib/constants';
import { formatDate, formatNumber } from '@/lib/format';
import { useAuth } from '@/store/auth';

import styles from './Users.module.css';

export function UsersPage(): JSX.Element {
  const { user } = useAuth();
  const isAdmin = user?.role === 'admin';
  const [searchParams] = useSearchParams();

  const [search, setSearch] = useState('');
  const [role, setRole] = useState('');

  // Переход из глобального поиска по ФИО мастера: фильтр подставляется из URL.
  useEffect(() => {
    const query = searchParams.get('search');
    if (query !== null) setSearch(query);
    const roleQuery = searchParams.get('role');
    if (roleQuery !== null) setRole(roleQuery);
  }, [searchParams]);

  const usersQuery = useQuery({
    queryKey: ['references', 'users', { role }],
    queryFn: () => references.users({ pageSize: 200, role: role || undefined, includeInactive: true }),
    enabled: isAdmin,
    retry: false,
  });

  const all = usersQuery.data?.items ?? [];
  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase();
    if (!term) return all;
    return all.filter((item) =>
      [item.fullName, item.email, item.phone, item.workshopName ?? ''].join(' ').toLowerCase().includes(term),
    );
  }, [all, search]);

  const columns = useMemo<ColumnDef<UserItem, unknown>[]>(
    () => [
      {
        id: 'fullName',
        accessorKey: 'fullName',
        header: 'Сотрудник',
        size: 260,
        cell: ({ row }) => (
          <span className={styles.cell}>
            <span className={styles.name}>{row.original.fullName}</span>
            <span className={styles.email}>{row.original.email}</span>
          </span>
        ),
      },
      {
        id: 'roleName',
        accessorKey: 'roleName',
        header: 'Роль',
        size: 150,
        cell: ({ row }) => (
          <Badge tone={row.original.role === 'admin' ? 'info' : row.original.role === 'manager' ? 'neutral' : 'muted'} plain>
            {row.original.roleName}
          </Badge>
        ),
      },
      { id: 'phone', accessorKey: 'phone', header: 'Телефон', size: 150, cell: ({ row }) => <span className={styles.muted}>{row.original.phone}</span> },
      { id: 'workshopName', accessorKey: 'workshopName', header: 'Цех', size: 180, cell: ({ row }) => <span className={styles.muted}>{row.original.workshopName ?? 'все цеха'}</span> },
      {
        id: 'crews',
        accessorKey: 'crews',
        header: 'Бригады',
        size: 160,
        cell: ({ row }) => <span className={styles.muted}>{row.original.crews.length ? row.original.crews.join(', ') : '—'}</span>,
      },
      {
        id: 'isActive',
        accessorKey: 'isActive',
        header: 'Статус',
        size: 110,
        cell: ({ row }) => (
          <Badge tone={row.original.isActive ? 'success' : 'danger'} plain>
            {row.original.isActive ? 'активен' : 'отключён'}
          </Badge>
        ),
      },
      {
        id: 'registeredAt',
        accessorKey: 'registeredAt',
        header: 'Зарегистрирован',
        size: 140,
        cell: ({ row }) => <span className={styles.muted}>{formatDate(row.original.registeredAt)}</span>,
      },
    ],
    [],
  );

  return (
    <div className="page">
      <header className="page-head">
        <div className="page-head__title">
          <h1>Пользователи</h1>
          <p className="page-head__hint">
            Учётные записи, роли и привязка к цехам. Управление доступно администратору.
          </p>
        </div>
        <div className="page-head__actions">
          <span className="badge badge--neutral badge--plain">
            <Icon name="shield" size={13} />
            RBAC API
          </span>
        </div>
      </header>

      {!isAdmin ? (
        <div className={styles.locked}>
          <span className={styles.lockIcon} aria-hidden="true">
            <Icon name="lock" size={22} />
          </span>
          <div>
            <p className={styles.lockTitle}>Раздел доступен только администратору</p>
            <p className={styles.lockText}>
              Ваша роль — «{user?.roleName ?? '—'}». API вернёт 403 FORBIDDEN на список пользователей;
              интерфейс не падает и показывает это сообщение.
            </p>
          </div>
        </div>
      ) : usersQuery.error instanceof ApiError && usersQuery.error.status === 403 ? (
        <ErrorState error={usersQuery.error} onRetry={() => usersQuery.refetch()} />
      ) : (
        <div className={styles.card}>
          <DataTable<UserItem>
            data={filtered}
            columns={columns}
            loading={usersQuery.isLoading}
            fetching={usersQuery.isFetching}
            error={usersQuery.error}
            onRetry={() => usersQuery.refetch()}
            searchValue={search}
            onSearchChange={setSearch}
            searchPlaceholder="ФИО, email, телефон…"
            filters={
              <select
                className="select select--inline"
                value={role}
                onChange={(event) => setRole(event.target.value)}
                aria-label="Фильтр по роли"
              >
                <option value="">Все роли</option>
                {Object.entries(ROLE_LABELS).map(([code, label]) => (
                  <option key={code} value={code}>
                    {label}
                  </option>
                ))}
              </select>
            }
            emptyTitle="Пользователи не найдены"
            footerNote={usersQuery.data ? `всего ${formatNumber(usersQuery.data.total)}` : undefined}
          />
        </div>
      )}

      <p className={styles.note}>
        <Icon name="info" size={14} />
        Создание и деактивация учётных записей — через API (POST /api/users, PATCH /api/users/&#123;id&#125;/active).
        Формы в веб-интерфейсе — W2.
      </p>
    </div>
  );
}
