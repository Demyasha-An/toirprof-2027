import { useQuery } from '@tanstack/react-query';
import type { ColumnDef, SortingState } from '@tanstack/react-table';
import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';

import { references, workOrders, type WorkOrderSortField } from '@/api/endpoints';
import type { WorkOrder } from '@/api/types';
import { StatusBadge } from '@/components/ui/Badge';
import { DataTable } from '@/components/ui/DataTable';
import { EmptyState, ErrorState } from '@/components/ui/Feedback';
import { Icon } from '@/components/ui/Icon';
import { Modal } from '@/components/ui/Modal';
import { SkeletonText } from '@/components/ui/Loading';
import { PAGE_SIZES, PRIORITIES, WORK_ORDER_STATUSES } from '@/lib/constants';
import { exportCsv } from '@/lib/export';
import {
  formatDate,
  formatDateTime,
  formatHours,
  formatMoney,
  shortName,
} from '@/lib/format';
import { toast } from '@/store/ui';

import detail from './detail.module.css';
import styles from './WorkOrders.module.css';

const SORTABLE: ReadonlySet<string> = new Set(['createdAt', 'number', 'priority', 'status', 'plannedStart']);

export function WorkOrdersPage(): JSX.Element {
  const [searchParams] = useSearchParams();

  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('');
  const [priority, setPriority] = useState('');
  const [workshopId, setWorkshopId] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');

  const [pageIndex, setPageIndex] = useState(0);
  const [pageSize, setPageSize] = useState<number>(PAGE_SIZES[0]);
  const [sorting, setSorting] = useState<SortingState>([{ id: 'createdAt', desc: true }]);
  const [selectedId, setSelectedId] = useState<number | null>(null);

  // Переходы с дашборда и глобального поиска приходят query-параметрами.
  useEffect(() => {
    setSearch(searchParams.get('search') ?? '');
    setStatus(searchParams.get('status') ?? '');
    setPriority(searchParams.get('priority') ?? '');
    setWorkshopId(searchParams.get('workshopId') ?? '');
    setDateFrom(searchParams.get('dateFrom') ?? '');
    setDateTo(searchParams.get('dateTo') ?? '');
    setPageIndex(0);
    const rawId = Number(searchParams.get('id'));
    if (Number.isInteger(rawId) && rawId > 0) setSelectedId(rawId);
  }, [searchParams]);

  const workshopsQuery = useQuery({
    queryKey: ['references', 'workshops'],
    queryFn: () => references.workshops(),
    staleTime: 10 * 60_000,
  });

  const activeSort = sorting[0];
  const serverSort = activeSort && SORTABLE.has(activeSort.id)
    ? (activeSort.id as WorkOrderSortField)
    : 'createdAt';
  const serverOrder: 'asc' | 'desc' = activeSort ? (activeSort.desc ? 'desc' : 'asc') : 'desc';

  const listQuery = useQuery({
    queryKey: [
      'work-orders',
      'list',
      { page: pageIndex + 1, pageSize, search, status, priority, workshopId, dateFrom, dateTo, serverSort, serverOrder },
    ],
    queryFn: () =>
      workOrders.list({
        page: pageIndex + 1,
        pageSize,
        search: search.trim() || undefined,
        status: status || undefined,
        priority: priority || undefined,
        workshopId: workshopId ? Number(workshopId) : undefined,
        dateFrom: dateFrom || undefined,
        dateTo: dateTo || undefined,
        sort: serverSort,
        order: serverOrder,
      }),
  });

  const resetFilters = () => {
    setSearch('');
    setStatus('');
    setPriority('');
    setWorkshopId('');
    setDateFrom('');
    setDateTo('');
    setPageIndex(0);
  };

  const hasFilters = Boolean(search || status || priority || workshopId || dateFrom || dateTo);

  const columns = useMemo<ColumnDef<WorkOrder, unknown>[]>(
    () => [
      {
        id: 'number',
        accessorKey: 'number',
        header: 'Номер',
        size: 118,
        cell: ({ row }) => <span className={styles.number}>{row.original.number}</span>,
      },
      {
        id: 'title',
        header: 'Заявка',
        size: 300,
        enableSorting: false,
        cell: ({ row }) => (
          <span className={styles.titleCell}>
            <span className={styles.title}>{row.original.title}</span>
            <span className={styles.subtitle}>
              {row.original.equipmentName ?? '—'}
              {row.original.workshopName ? ` · ${row.original.workshopName}` : ''}
            </span>
          </span>
        ),
      },
      {
        id: 'status',
        accessorKey: 'status',
        header: 'Статус',
        size: 150,
        cell: ({ row }) => <StatusBadge value={row.original.status} />,
      },
      {
        id: 'priority',
        accessorKey: 'priority',
        header: 'Приоритет',
        size: 120,
        cell: ({ row }) => <StatusBadge value={row.original.priority} />,
      },
      {
        id: 'orderType',
        header: 'Тип',
        size: 108,
        enableSorting: false,
        cell: ({ row }) => <StatusBadge value={row.original.orderType} />,
      },
      {
        id: 'workshopName',
        header: 'Цех',
        size: 160,
        enableSorting: false,
        meta: { className: styles.colTablet },
        cell: ({ row }) => <span className={styles.mutedCell}>{row.original.workshopName ?? '—'}</span>,
      },
      {
        id: 'crewName',
        header: 'Бригада',
        size: 130,
        enableSorting: false,
        meta: { className: styles.colTablet },
        cell: ({ row }) => <span className={styles.mutedCell}>{row.original.crewName ?? '—'}</span>,
      },
      {
        id: 'plannedStart',
        accessorKey: 'plannedStart',
        header: 'План',
        size: 150,
        cell: ({ row }) => (
          <span className={styles.mutedCell}>
            {row.original.plannedStart ? formatDate(row.original.plannedStart) : '—'}
          </span>
        ),
      },
      {
        id: 'createdAt',
        accessorKey: 'createdAt',
        header: 'Создана',
        size: 150,
        cell: ({ row }) => <span className={styles.mutedCell}>{formatDate(row.original.createdAt)}</span>,
      },
    ],
    [],
  );

  const rows = listQuery.data?.items ?? [];

  const handleExport = () => {
    if (rows.length === 0) return;
    exportCsv<WorkOrder>(
      `заявки-${new Date().toISOString().slice(0, 10)}.csv`,
      [
        { key: 'number', title: 'Номер', value: (row) => row.number },
        { key: 'title', title: 'Тема', value: (row) => row.title },
        { key: 'status', title: 'Статус', value: (row) => row.status },
        { key: 'priority', title: 'Приоритет', value: (row) => row.priority },
        { key: 'orderType', title: 'Тип', value: (row) => row.orderType },
        { key: 'equipment', title: 'Оборудование', value: (row) => row.equipmentName ?? '' },
        { key: 'workshop', title: 'Цех', value: (row) => row.workshopName ?? '' },
        { key: 'crew', title: 'Бригада', value: (row) => row.crewName ?? '' },
        { key: 'plannedStart', title: 'План начала', value: (row) => row.plannedStart ?? '' },
        { key: 'plannedEnd', title: 'План окончания', value: (row) => row.plannedEnd ?? '' },
        { key: 'createdAt', title: 'Создана', value: (row) => row.createdAt },
      ],
      rows,
    );
    toast.success('Выгрузка сформирована', `CSV: ${rows.length} строк текущей страницы`);
  };

  return (
    <div className="page">
      <header className="page-head">
        <div className="page-head__title">
          <h1>Заявки</h1>
          <p className="page-head__hint">
            Жизненный цикл: создана → назначена → в работе → выполнена → закрыта
          </p>
        </div>
        <div className="page-head__actions">
          {hasFilters && (
            <button type="button" className="btn btn--ghost" onClick={resetFilters}>
              <Icon name="close" size={14} />
              Сбросить фильтры
            </button>
          )}
          <button type="button" className="btn" onClick={handleExport} disabled={rows.length === 0}>
            <Icon name="download" size={15} />
            Экспорт CSV
          </button>
        </div>
      </header>

      <div className={styles.card}>
        <DataTable<WorkOrder>
          data={rows}
          columns={columns}
          loading={listQuery.isLoading}
          fetching={listQuery.isFetching}
          error={listQuery.error}
          onRetry={() => listQuery.refetch()}
          searchValue={search}
          onSearchChange={(value) => {
            setSearch(value);
            setPageIndex(0);
          }}
          searchPlaceholder="Номер, тема, оборудование…"
          filters={
            <>
              <select
                className="select select--inline"
                value={status}
                onChange={(event) => {
                  setStatus(event.target.value);
                  setPageIndex(0);
                }}
                aria-label="Фильтр по статусу"
              >
                <option value="">Все статусы</option>
                {WORK_ORDER_STATUSES.map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </select>

              <select
                className="select select--inline"
                value={priority}
                onChange={(event) => {
                  setPriority(event.target.value);
                  setPageIndex(0);
                }}
                aria-label="Фильтр по приоритету"
              >
                <option value="">Все приоритеты</option>
                {PRIORITIES.map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </select>

              <select
                className="select select--inline"
                value={workshopId}
                onChange={(event) => {
                  setWorkshopId(event.target.value);
                  setPageIndex(0);
                }}
                aria-label="Фильтр по цеху"
              >
                <option value="">Все цеха</option>
                {(workshopsQuery.data ?? []).map((workshop) => (
                  <option key={workshop.id} value={workshop.id}>
                    {workshop.name}
                  </option>
                ))}
              </select>

              <input
                type="date"
                className="input input--inline"
                value={dateFrom}
                onChange={(event) => {
                  setDateFrom(event.target.value);
                  setPageIndex(0);
                }}
                aria-label="Период с"
                title="Плановая дата с"
              />
              <input
                type="date"
                className="input input--inline"
                value={dateTo}
                onChange={(event) => {
                  setDateTo(event.target.value);
                  setPageIndex(0);
                }}
                aria-label="Период по"
                title="Плановая дата по"
              />
            </>
          }
          pagination={{
            mode: 'server',
            pageIndex,
            pageSize,
            total: listQuery.data?.total ?? 0,
            onPageChange: setPageIndex,
            onPageSizeChange: (size) => {
              setPageSize(size);
              setPageIndex(0);
            },
          }}
          sorting={{ mode: 'server', sorting, onSortingChange: (next) => { setSorting(next); setPageIndex(0); } }}
          onRowClick={(row) => setSelectedId(row.id)}
          emptyTitle="Заявки не найдены"
          emptyDescription="Измените условия фильтра или создайте заявку в графике ТО."
          footerNote={listQuery.data ? `всего ${listQuery.data.total}` : undefined}
        />
      </div>

      <WorkOrderModal id={selectedId} onClose={() => setSelectedId(null)} />
    </div>
  );
}

// ---------------------------------------------------------------------------
// Карточка заявки
// ---------------------------------------------------------------------------

function WorkOrderModal({ id, onClose }: { id: number | null; onClose: () => void }): JSX.Element {
  const detailQuery = useQuery({
    queryKey: ['work-orders', 'detail', id],
    queryFn: () => workOrders.get(id as number),
    enabled: id !== null,
  });

  const order = detailQuery.data;

  return (
    <Modal
      open={id !== null}
      onClose={onClose}
      size="lg"
      title={order ? order.number : 'Заявка'}
      subtitle={order ? order.title : 'Загрузка карточки…'}
      footer={
        <>
          <span className={styles.modalHint}>
            {order ? `Создана ${formatDateTime(order.createdAt)}` : ''}
          </span>
          <button type="button" className="btn" onClick={onClose}>
            Закрыть
          </button>
        </>
      }
    >
      {detailQuery.error ? (
        <ErrorState error={detailQuery.error} onRetry={() => detailQuery.refetch()} />
      ) : detailQuery.isLoading || !order ? (
        <SkeletonText lines={8} />
      ) : (
        <>
          <div className={detail.chips} style={{ marginBottom: 16 }}>
            <StatusBadge value={order.status} />
            <StatusBadge value={order.priority} />
            <StatusBadge value={order.orderType} />
            {order.downtimeHours !== null && (
              <span className="badge badge--neutral">Простой: {formatHours(order.downtimeHours)}</span>
            )}
          </div>

          <dl className={detail.meta}>
            <div className={detail.metaItem}>
              <dt className={detail.metaLabel}>Оборудование</dt>
              <dd className={detail.metaValue}>
                {order.equipmentName ?? '—'} {order.inventoryNumber ? `(${order.inventoryNumber})` : ''}
              </dd>
            </div>
            <div className={detail.metaItem}>
              <dt className={detail.metaLabel}>Цех</dt>
              <dd className={detail.metaValue}>{order.workshopName ?? '—'}</dd>
            </div>
            <div className={detail.metaItem}>
              <dt className={detail.metaLabel}>Бригада</dt>
              <dd className={detail.metaValue}>{order.crewName ?? 'не назначена'}</dd>
            </div>
            <div className={detail.metaItem}>
              <dt className={detail.metaLabel}>Вид ТО</dt>
              <dd className={detail.metaValue}>{order.maintenanceTypeName ?? '—'}</dd>
            </div>
            <div className={detail.metaItem}>
              <dt className={detail.metaLabel}>План</dt>
              <dd className={detail.metaValue}>
                {order.plannedStart ? formatDate(order.plannedStart) : '—'} —{' '}
                {order.plannedEnd ? formatDate(order.plannedEnd) : '—'}
              </dd>
            </div>
            <div className={detail.metaItem}>
              <dt className={detail.metaLabel}>Факт</dt>
              <dd className={detail.metaValue}>
                {order.actualStart || order.actualEnd
                  ? `${order.actualStart ? formatDateTime(order.actualStart) : '—'} — ${
                      order.actualEnd ? formatDateTime(order.actualEnd) : '—'
                    }`
                  : '—'}
              </dd>
            </div>
            <div className={detail.metaItem}>
              <dt className={detail.metaLabel}>Постановщик</dt>
              <dd className={detail.metaValue}>{shortName(order.createdByName) || '—'}</dd>
            </div>
            <div className={detail.metaItem}>
              <dt className={detail.metaLabel}>Стоимость материалов</dt>
              <dd className={detail.metaValue}>{formatMoney(order.materialCost)}</dd>
            </div>
          </dl>

          {order.description && (
            <div className={detail.section}>
              <p className={detail.sectionTitle}>Описание</p>
              <p className={detail.text}>{order.description}</p>
            </div>
          )}

          {order.failureReason && (
            <div className={detail.section}>
              <p className={detail.sectionTitle}>Причина отказа</p>
              <p className={detail.callout}>{order.failureReason}</p>
            </div>
          )}

          {order.completionReport && (
            <div className={detail.section}>
              <p className={detail.sectionTitle}>Отчёт о выполнении</p>
              <p className={detail.text}>{order.completionReport}</p>
            </div>
          )}

          <div className={detail.section}>
            <p className={detail.sectionTitle}>Списание материалов</p>
            {order.materials.length === 0 ? (
              <EmptyState title="Материалы не списывались" compact icon="info" />
            ) : (
              <table className={detail.miniTable}>
                <thead>
                  <tr>
                    <th>Материал</th>
                    <th>Кол-во</th>
                    <th>Цена</th>
                    <th>Стоимость</th>
                  </tr>
                </thead>
                <tbody>
                  {order.materials.map((material) => (
                    <tr key={material.id}>
                      <td>
                        {material.materialName ?? `#${material.materialId}`}
                        {material.sku ? ` · ${material.sku}` : ''}
                      </td>
                      <td>
                        {material.quantity} {material.unit ?? ''}
                      </td>
                      <td>{formatMoney(material.unitPrice)}</td>
                      <td>
                        <strong>{formatMoney(material.cost)}</strong>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>

          <div className={detail.section}>
            <p className={detail.sectionTitle}>История</p>
            {order.timeline.length === 0 ? (
              <EmptyState title="История пуста" compact icon="info" />
            ) : (
              <ol className={detail.timeline}>
                {order.timeline.map((item) => (
                  <li key={item.id} className={detail.timelineItem}>
                    <p className={detail.timelineText}>
                      {item.summary ??
                        `${item.operation}${item.toStatus ? ` → ${item.toStatus}` : ''}`}
                    </p>
                    <p className={detail.timelineTime}>
                      {formatDateTime(item.createdAt)}
                      {item.userName ? ` · ${shortName(item.userName)}` : ''}
                    </p>
                  </li>
                ))}
              </ol>
            )}
          </div>
        </>
      )}
    </Modal>
  );
}
