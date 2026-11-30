import { useQuery } from '@tanstack/react-query';
import type { ColumnDef } from '@tanstack/react-table';
import { useMemo, useState } from 'react';

import { references } from '@/api/endpoints';
import type { Crew, MaintenanceType, Material, Workshop } from '@/api/types';
import { Badge } from '@/components/ui/Badge';
import { DataTable } from '@/components/ui/DataTable';
import { Icon } from '@/components/ui/Icon';
import { formatMoney, formatNumber } from '@/lib/format';

import styles from './References.module.css';

type Tab = 'types' | 'materials' | 'crews' | 'workshops';

const TABS: Array<{ id: Tab; label: string; icon: 'wrench' | 'references' | 'users' | 'equipment' }> = [
  { id: 'types', label: 'Виды ТО', icon: 'wrench' },
  { id: 'materials', label: 'Материалы', icon: 'references' },
  { id: 'crews', label: 'Бригады', icon: 'users' },
  { id: 'workshops', label: 'Цеха', icon: 'equipment' },
];

export function ReferencesPage(): JSX.Element {
  const [tab, setTab] = useState<Tab>('types');
  const [search, setSearch] = useState('');

  const typesQuery = useQuery({
    queryKey: ['references', 'maintenance-types'],
    queryFn: () => references.maintenanceTypes(true),
    enabled: tab === 'types',
    staleTime: 5 * 60_000,
  });

  const materialsQuery = useQuery({
    queryKey: ['references', 'materials'],
    queryFn: () => references.materials({ pageSize: 200, includeInactive: true }),
    enabled: tab === 'materials',
    staleTime: 5 * 60_000,
  });

  const crewsQuery = useQuery({
    queryKey: ['references', 'crews'],
    queryFn: () => references.crews({ pageSize: 200, includeInactive: true }),
    enabled: tab === 'crews',
    staleTime: 5 * 60_000,
  });

  const workshopsQuery = useQuery({
    queryKey: ['references', 'workshops'],
    queryFn: () => references.workshops(),
    enabled: tab === 'workshops',
    staleTime: 10 * 60_000,
  });

  const typeColumns = useMemo<ColumnDef<MaintenanceType, unknown>[]>(
    () => [
      { id: 'code', accessorKey: 'code', header: 'Код', size: 90, cell: ({ row }) => <span className={styles.code}>{row.original.code}</span> },
      {
        id: 'name',
        accessorKey: 'name',
        header: 'Вид ТО',
        size: 260,
        cell: ({ row }) => (
          <span className={styles.cell}>
            <span className={styles.primary}>{row.original.name}</span>
            <span className={styles.secondary}>{row.original.description ?? '—'}</span>
          </span>
        ),
      },
      {
        id: 'intervalDays',
        accessorKey: 'intervalDays',
        header: 'Периодичность',
        size: 140,
        cell: ({ row }) => (
          <span className={styles.muted}>
            {row.original.intervalDays ? `${row.original.intervalDays} дн.` : row.original.intervalHours ? `${row.original.intervalHours} ч` : 'по событию'}
          </span>
        ),
      },
      {
        id: 'plannedDurationHours',
        accessorKey: 'plannedDurationHours',
        header: 'Длительность',
        size: 120,
        cell: ({ row }) => <span className={styles.num}>{formatNumber(row.original.plannedDurationHours, 0)} ч</span>,
      },
      {
        id: 'requiresShutdown',
        accessorKey: 'requiresShutdown',
        header: 'Останов',
        size: 100,
        cell: ({ row }) => (
          <Badge tone={row.original.requiresShutdown ? 'warning' : 'neutral'} plain>
            {row.original.requiresShutdown ? 'требуется' : 'нет'}
          </Badge>
        ),
      },
      {
        id: 'isActive',
        accessorKey: 'isActive',
        header: 'Активен',
        size: 90,
        cell: ({ row }) => (
          <Badge tone={row.original.isActive ? 'success' : 'muted'} plain>
            {row.original.isActive ? 'да' : 'нет'}
          </Badge>
        ),
      },
      {
        id: 'usageCount',
        accessorKey: 'usageCount',
        header: 'В графике',
        size: 100,
        cell: ({ row }) => <span className={styles.num}>{formatNumber(row.original.usageCount)}</span>,
      },
    ],
    [],
  );

  const materialColumns = useMemo<ColumnDef<Material, unknown>[]>(
    () => [
      { id: 'sku', accessorKey: 'sku', header: 'Артикул', size: 110, cell: ({ row }) => <span className={styles.code}>{row.original.sku}</span> },
      { id: 'name', accessorKey: 'name', header: 'Материал', size: 260, cell: ({ row }) => <span className={styles.primary}>{row.original.name}</span> },
      { id: 'unit', accessorKey: 'unit', header: 'Ед.', size: 70, cell: ({ row }) => <span className={styles.muted}>{row.original.unit}</span> },
      {
        id: 'stock',
        accessorKey: 'stock',
        header: 'Остаток',
        size: 110,
        cell: ({ row }) => (
          <span className={row.original.isShortage ? styles.shortage : styles.num} title={row.original.isShortage ? 'Остаток ниже минимума' : undefined}>
            {formatNumber(row.original.stock, 2)}
          </span>
        ),
      },
      {
        id: 'minStock',
        accessorKey: 'minStock',
        header: 'Минимум',
        size: 100,
        cell: ({ row }) => <span className={styles.muted}>{formatNumber(row.original.minStock, 2)}</span>,
      },
      { id: 'location', accessorKey: 'location', header: 'Место', size: 140, cell: ({ row }) => <span className={styles.muted}>{row.original.location ?? '—'}</span> },
      { id: 'price', accessorKey: 'price', header: 'Цена', size: 110, cell: ({ row }) => <span className={styles.num}>{formatMoney(row.original.price)}</span> },
      {
        id: 'status',
        accessorKey: 'isActive',
        header: 'Статус',
        size: 130,
        cell: ({ row }) =>
          row.original.isShortage ? (
            <Badge tone="danger">дефицит</Badge>
          ) : (
            <Badge tone={row.original.isActive ? 'success' : 'muted'} plain>
              {row.original.isActive ? 'активен' : 'архив'}
            </Badge>
          ),
      },
    ],
    [],
  );

  const crewColumns = useMemo<ColumnDef<Crew, unknown>[]>(
    () => [
      { id: 'code', accessorKey: 'code', header: 'Код', size: 90, cell: ({ row }) => <span className={styles.code}>{row.original.code}</span> },
      { id: 'name', accessorKey: 'name', header: 'Бригада', size: 240, cell: ({ row }) => <span className={styles.primary}>{row.original.name}</span> },
      { id: 'specialty', accessorKey: 'specialty', header: 'Специальность', size: 200, cell: ({ row }) => <span className={styles.muted}>{row.original.specialty ?? '—'}</span> },
      { id: 'workshopName', accessorKey: 'workshopName', header: 'Цех', size: 200, cell: ({ row }) => <span className={styles.muted}>{row.original.workshopName ?? '—'}</span> },
      { id: 'memberCount', accessorKey: 'memberCount', header: 'Состав', size: 100, cell: ({ row }) => <span className={styles.num}>{formatNumber(row.original.memberCount)} чел.</span> },
      {
        id: 'isActive',
        accessorKey: 'isActive',
        header: 'Статус',
        size: 120,
        cell: ({ row }) => (
          <Badge tone={row.original.isActive ? 'success' : 'muted'} plain>
            {row.original.isActive ? 'активна' : 'неактивна'}
          </Badge>
        ),
      },
    ],
    [],
  );

  const workshopColumns = useMemo<ColumnDef<Workshop, unknown>[]>(
    () => [
      { id: 'code', accessorKey: 'code', header: 'Код', size: 100, cell: ({ row }) => <span className={styles.code}>{row.original.code}</span> },
      { id: 'name', accessorKey: 'name', header: 'Наименование цеха', size: 300, cell: ({ row }) => <span className={styles.primary}>{row.original.name}</span> },
    ],
    [],
  );

  const term = search.trim().toLowerCase();
  const filterFn = <T,>(items: T[], pick: (item: T) => string): T[] =>
    term ? items.filter((item) => pick(item).toLowerCase().includes(term)) : items;

  return (
    <div className="page">
      <header className="page-head">
        <div className="page-head__title">
          <h1>Справочники</h1>
          <p className="page-head__hint">
            Нормативно-справочная информация: виды ТО, складские позиции, бригады и цеха.
          </p>
        </div>
      </header>

      <div className={styles.tabs} role="tablist" aria-label="Разделы справочников">
        {TABS.map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={tab === item.id}
            className={[styles.tab, tab === item.id ? styles.tabActive : ''].join(' ')}
            onClick={() => {
              setTab(item.id);
              setSearch('');
            }}
          >
            <Icon name={item.icon} size={15} />
            {item.label}
          </button>
        ))}
      </div>

      <div className={styles.card}>
        {tab === 'types' && (
          <DataTable<MaintenanceType>
            data={filterFn(typesQuery.data ?? [], (item) => `${item.code} ${item.name} ${item.description ?? ''}`)}
            columns={typeColumns}
            loading={typesQuery.isLoading}
            error={typesQuery.error}
            onRetry={() => typesQuery.refetch()}
            searchValue={search}
            onSearchChange={setSearch}
            searchPlaceholder="Код или название вида ТО…"
            emptyTitle="Виды ТО не найдены"
          />
        )}

        {tab === 'materials' && (
          <DataTable<Material>
            data={filterFn(materialsQuery.data?.items ?? [], (item) => `${item.sku} ${item.name} ${item.location ?? ''}`)}
            columns={materialColumns}
            loading={materialsQuery.isLoading}
            error={materialsQuery.error}
            onRetry={() => materialsQuery.refetch()}
            searchValue={search}
            onSearchChange={setSearch}
            searchPlaceholder="Артикул, название, место хранения…"
            emptyTitle="Материалы не найдены"
            footerNote={materialsQuery.data ? `всего ${materialsQuery.data.total}` : undefined}
          />
        )}

        {tab === 'crews' && (
          <DataTable<Crew>
            data={filterFn(crewsQuery.data?.items ?? [], (item) => `${item.code} ${item.name} ${item.specialty ?? ''}`)}
            columns={crewColumns}
            loading={crewsQuery.isLoading}
            error={crewsQuery.error}
            onRetry={() => crewsQuery.refetch()}
            searchValue={search}
            onSearchChange={setSearch}
            searchPlaceholder="Код, название, специальность…"
            emptyTitle="Бригады не найдены"
          />
        )}

        {tab === 'workshops' && (
          <DataTable<Workshop>
            data={filterFn(workshopsQuery.data ?? [], (item) => `${item.code} ${item.name}`)}
            columns={workshopColumns}
            loading={workshopsQuery.isLoading}
            error={workshopsQuery.error}
            onRetry={() => workshopsQuery.refetch()}
            searchValue={search}
            onSearchChange={setSearch}
            searchPlaceholder="Код или название цеха…"
            emptyTitle="Цеха не найдены"
          />
        )}
      </div>

      <p className={styles.note}>
        <Icon name="info" size={14} />
        Редактирование справочников доступно ролям admin/engineer через API; интерфейсные формы
        создания и правки — в следующей итерации (W2).
      </p>
    </div>
  );
}
