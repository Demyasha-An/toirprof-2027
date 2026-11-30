import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { ColumnDef } from '@tanstack/react-table';
import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';

import { references, schedule } from '@/api/endpoints';
import type { ScheduleEntry } from '@/api/types';
import { StatusBadge } from '@/components/ui/Badge';
import { DataTable } from '@/components/ui/DataTable';
import { EmptyState, FieldError } from '@/components/ui/Feedback';
import { Icon } from '@/components/ui/Icon';
import { Spinner } from '@/components/ui/Loading';
import { Modal } from '@/components/ui/Modal';
import { SCHEDULE_STATUSES } from '@/lib/constants';
import { exportCsv } from '@/lib/export';
import { daysLeftLabel, formatDate, formatNumber } from '@/lib/format';
import { filterBySearch } from '@/lib/search';
import { pushToast } from '@/store/ui';

import detail from './detail.module.css';
import styles from './Schedule.module.css';

export function SchedulePage(): JSX.Element {
  const [searchParams] = useSearchParams();
  const [status, setStatus] = useState('');
  const [workshopId, setWorkshopId] = useState('');
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState<ScheduleEntry | null>(null);
  const [progress, setProgress] = useState<{ loaded: number; total: number } | null>(null);

  useEffect(() => {
    setStatus(searchParams.get('status') ?? '');
    setWorkshopId(searchParams.get('workshopId') ?? '');
  }, [searchParams]);

  const workshopsQuery = useQuery({
    queryKey: ['references', 'workshops'],
    queryFn: () => references.workshops(),
    staleTime: 10 * 60_000,
  });

  // API отдаёт максимум 200 строк на страницу: грузим все страницы, чтобы
  // поиск и CSV работали по полному набору, а не по первым 200 записям.
  const listQuery = useQuery({
    queryKey: ['schedule', 'all', { status, workshopId }],
    queryFn: ({ signal }) => {
      setProgress({ loaded: 0, total: 0 });
      return schedule.listAll(
        {
          status: status || undefined,
          workshopId: workshopId ? Number(workshopId) : undefined,
        },
        {
          signal,
          maxPages: 500,
          onProgress: (page) => setProgress({ loaded: page.loaded, total: page.total }),
        },
      );
    },
  });

  const all = listQuery.data?.items ?? [];
  const total = listQuery.data?.total ?? all.length;
  const truncated = listQuery.data?.truncated ?? false;
  const filtered = useMemo(() => filterBySearch(all, search, (item) => [
    item.equipmentName,
    item.inventoryNumber,
    item.maintenanceTypeName,
    item.crewName,
    item.workshopName,
  ]), [all, search]);

  const columns = useMemo<ColumnDef<ScheduleEntry, unknown>[]>(
    () => [
      {
        id: 'plannedDate',
        accessorKey: 'plannedDate',
        header: 'Плановая дата',
        size: 130,
        cell: ({ row }) => (
          <span className={row.original.isOverdue ? styles.overdue : styles.date}>
            {formatDate(row.original.plannedDate)}
          </span>
        ),
      },
      {
        id: 'equipmentName',
        accessorKey: 'equipmentName',
        header: 'Оборудование',
        size: 280,
        cell: ({ row }) => (
          <span className={styles.titleCell}>
            <span className={styles.title}>{row.original.equipmentName ?? '—'}</span>
            <span className={styles.subtitle}>
              {row.original.inventoryNumber ?? ''}
              {row.original.workshopName ? ` · ${row.original.workshopName}` : ''}
            </span>
          </span>
        ),
      },
      {
        id: 'maintenanceTypeName',
        accessorKey: 'maintenanceTypeName',
        header: 'Вид ТО',
        size: 170,
        cell: ({ row }) => <span className={styles.muted}>{row.original.maintenanceTypeName ?? '—'}</span>,
      },
      {
        id: 'status',
        accessorKey: 'status',
        header: 'Статус',
        size: 140,
        cell: ({ row }) => <StatusBadge value={row.original.status} />,
      },
      {
        id: 'crewName',
        accessorKey: 'crewName',
        header: 'Бригада',
        size: 130,
        cell: ({ row }) => <span className={styles.muted}>{row.original.crewName ?? '—'}</span>,
      },
      {
        id: 'daysLeft',
        accessorKey: 'daysLeft',
        header: 'Срок',
        size: 150,
        cell: ({ row }) => {
          const closed = row.original.status === 'Выполнено' || row.original.status === 'Отменено';
          if (closed) return <span className={styles.muted}>—</span>;
          return (
            <span className={row.original.isOverdue ? styles.overdue : styles.muted}>
              {daysLeftLabel(row.original.daysLeft)}
            </span>
          );
        },
      },
      {
        id: 'completedDate',
        accessorKey: 'completedDate',
        header: 'Выполнено',
        size: 120,
        cell: ({ row }) => (
          <span className={styles.muted}>
            {row.original.completedDate ? formatDate(row.original.completedDate) : '—'}
          </span>
        ),
      },
    ],
    [],
  );

  const handleExport = () => {
    if (listQuery.isFetching) {
      pushToast({
        kind: 'info',
        title: 'График ещё загружается',
        description: 'Дождитесь полной загрузки — CSV формируется по всему набору.',
      });
      return;
    }
    if (filtered.length === 0) return;
    exportCsv<ScheduleEntry>(
      `график-то-${new Date().toISOString().slice(0, 10)}.csv`,
      [
        { key: 'plannedDate', title: 'Плановая дата', value: (row) => row.plannedDate },
        { key: 'equipment', title: 'Оборудование', value: (row) => row.equipmentName ?? '' },
        { key: 'inventory', title: 'Инв. номер', value: (row) => row.inventoryNumber ?? '' },
        { key: 'type', title: 'Вид ТО', value: (row) => row.maintenanceTypeName ?? '' },
        { key: 'status', title: 'Статус', value: (row) => row.status },
        { key: 'crew', title: 'Бригада', value: (row) => row.crewName ?? '' },
        { key: 'completed', title: 'Дата выполнения', value: (row) => row.completedDate ?? '' },
        { key: 'workshop', title: 'Цех', value: (row) => row.workshopName ?? '' },
      ],
      filtered,
    );
    pushToast({
      kind: truncated ? 'warning' : 'success',
      title: 'Выгрузка сформирована',
      description: truncated
        ? `CSV: ${filtered.length} записей — API вернул слишком много страниц, набор неполный. Уточните фильтры.`
        : `CSV: ${filtered.length} записей (полный отфильтрованный набор)`,
    });
  };

  const loadedLabel =
    all.length === total
      ? `всего ${formatNumber(total)} записей`
      : `загружено ${formatNumber(all.length)} из ${formatNumber(total)} записей`;

  const progressNote =
    listQuery.isFetching && progress && progress.total > 0
      ? ` · загрузка ${formatNumber(progress.loaded)}/${formatNumber(progress.total)}`
      : '';

  return (
    <div className="page">
      <header className="page-head">
        <div className="page-head__title">
          <h1>График ТО</h1>
          <p className="page-head__hint">
            Плановое обслуживание по оборудованию: сроки, бригады, просрочки и создание заявок.
          </p>
        </div>
        <div className="page-head__actions">
          <button
            type="button"
            className="btn"
            onClick={handleExport}
            disabled={filtered.length === 0 || listQuery.isFetching}
            title="CSV по всему отфильтрованному набору"
          >
            <Icon name="download" size={15} />
            Экспорт CSV
          </button>
        </div>
      </header>

      {truncated && (
        <div className={styles.notice} role="alert">
          <Icon name="alert" size={15} />
          <span>
            API вернул больше страниц, чем разрешено загрузить за один раз: показаны первые{' '}
            {formatNumber(all.length)} записей из {formatNumber(total)}. Уточните фильтры
            (цех, статус), чтобы получить полный набор.
          </span>
        </div>
      )}

      <div className={styles.card}>
        <DataTable<ScheduleEntry>
          data={filtered}
          columns={columns}
          loading={listQuery.isLoading}
          fetching={listQuery.isFetching}
          error={listQuery.error}
          onRetry={() => listQuery.refetch()}
          searchValue={search}
          onSearchChange={setSearch}
          searchPlaceholder="Оборудование, инв. номер, бригада…"
          filters={
            <>
              <select
                className="select select--inline"
                value={status}
                onChange={(event) => setStatus(event.target.value)}
                aria-label="Фильтр по статусу"
              >
                <option value="">Все статусы</option>
                {SCHEDULE_STATUSES.map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </select>

              <select
                className="select select--inline"
                value={workshopId}
                onChange={(event) => setWorkshopId(event.target.value)}
                aria-label="Фильтр по цеху"
              >
                <option value="">Все цеха</option>
                {(workshopsQuery.data ?? []).map((workshop) => (
                  <option key={workshop.id} value={workshop.id}>
                    {workshop.name}
                  </option>
                ))}
              </select>
            </>
          }
          onRowClick={(row) => setSelected(row)}
          emptyTitle="Записи графика не найдены"
          emptyDescription="Измените фильтры или добавьте записи в график ТО."
          footerNote={`${loadedLabel}${progressNote}${search.trim() ? ` · найдено ${formatNumber(filtered.length)}` : ''}`}
        />
      </div>

      <ScheduleModal entry={selected} onClose={() => setSelected(null)} />
    </div>
  );
}

function ScheduleModal({ entry, onClose }: { entry: ScheduleEntry | null; onClose: () => void }): JSX.Element {
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  const planMutation = useMutation({
    mutationFn: (id: number) => schedule.plan(id),
    onSuccess: (order) => {
      pushToast({
        kind: 'success',
        title: 'Заявка создана',
        description: `${order.number}: ${order.title}`,
      });
      void queryClient.invalidateQueries({ queryKey: ['schedule'] });
      void queryClient.invalidateQueries({ queryKey: ['work-orders'] });
      void queryClient.invalidateQueries({ queryKey: ['dashboard'] });
      onClose();
      navigate(`/work-orders?search=${encodeURIComponent(order.number)}`);
    },
    onError: (error) => {
      const message = error instanceof Error ? error.message : 'Не удалось создать заявку';
      pushToast({ kind: 'error', title: 'Ошибка создания заявки', description: message });
    },
  });

  const canPlan = entry && !entry.workOrderId && entry.status !== 'Выполнено' && entry.status !== 'Отменено';

  return (
    <Modal
      open={entry !== null}
      onClose={onClose}
      size="md"
      title={entry ? `Запись №${entry.id} · ${entry.maintenanceTypeName ?? 'ТО'}` : 'Запись графика'}
      subtitle={entry?.equipmentName ?? undefined}
      footer={
        <>
          {entry?.workOrderNumber && (
            <button
              type="button"
              className="btn btn--ghost"
              onClick={() => {
                onClose();
                navigate(`/work-orders?search=${encodeURIComponent(entry.workOrderNumber ?? '')}`);
              }}
            >
              <Icon name="orders" size={14} />
              Заявка {entry.workOrderNumber}
            </button>
          )}
          <button type="button" className="btn" onClick={onClose}>
            Закрыть
          </button>
          <button
            type="button"
            className="btn btn--primary"
            disabled={!canPlan || planMutation.isPending}
            onClick={() => entry && planMutation.mutate(entry.id)}
            title={canPlan ? 'Создать заявку по записи графика' : 'Заявка уже создана или запись закрыта'}
          >
            {planMutation.isPending ? <span className="btn__spinner" aria-hidden="true" /> : <Icon name="plus" size={15} />}
            Создать заявку
          </button>
        </>
      }
    >
      {!entry ? (
        <Spinner label="Загрузка…" />
      ) : (
        <>
          <div className={detail.chips} style={{ marginBottom: 16 }}>
            <StatusBadge value={entry.status} />
            {entry.isOverdue && <span className="badge badge--danger">Просрочено</span>}
            <span className="badge badge--neutral">{daysLeftLabel(entry.daysLeft)}</span>
          </div>

          <dl className={detail.meta}>
            <div className={detail.metaItem}>
              <dt className={detail.metaLabel}>Оборудование</dt>
              <dd className={detail.metaValue}>
                {entry.equipmentName ?? '—'} {entry.inventoryNumber ? `(${entry.inventoryNumber})` : ''}
              </dd>
            </div>
            <div className={detail.metaItem}>
              <dt className={detail.metaLabel}>Цех</dt>
              <dd className={detail.metaValue}>{entry.workshopName ?? '—'}</dd>
            </div>
            <div className={detail.metaItem}>
              <dt className={detail.metaLabel}>Вид ТО</dt>
              <dd className={detail.metaValue}>
                {entry.maintenanceTypeName ?? '—'}
                {entry.intervalDays ? ` · каждые ${entry.intervalDays} дн.` : ''}
              </dd>
            </div>
            <div className={detail.metaItem}>
              <dt className={detail.metaLabel}>Плановая дата</dt>
              <dd className={detail.metaValue}>{formatDate(entry.plannedDate)}</dd>
            </div>
            <div className={detail.metaItem}>
              <dt className={detail.metaLabel}>Бригада</dt>
              <dd className={detail.metaValue}>{entry.crewName ?? 'не назначена'}</dd>
            </div>
            <div className={detail.metaItem}>
              <dt className={detail.metaLabel}>Дата выполнения</dt>
              <dd className={detail.metaValue}>
                {entry.completedDate ? formatDate(entry.completedDate) : '—'}
              </dd>
            </div>
          </dl>

          {entry.notes && (
            <div className={detail.section}>
              <p className={detail.sectionTitle}>Примечание</p>
              <p className={detail.text}>{entry.notes}</p>
            </div>
          )}

          {entry.workOrderId && (
            <div className={detail.section}>
              <p className={detail.sectionTitle}>Связанная заявка</p>
              <p className={detail.text}>
                {entry.workOrderNumber ?? `#${entry.workOrderId}`} — заявка уже создана по этой записи.
              </p>
            </div>
          )}

          {planMutation.error && (
            <div className={detail.section}>
              <FieldError
                message={
                  planMutation.error instanceof Error
                    ? planMutation.error.message
                    : 'Не удалось создать заявку'
                }
              />
            </div>
          )}

          {!canPlan && !entry.workOrderId && (
            <div className={detail.section}>
              <EmptyState
                title="Заявка не требуется"
                description="Запись уже выполнена или отменена — создание заявки недоступно."
                compact
                icon="info"
              />
            </div>
          )}
        </>
      )}
    </Modal>
  );
}
