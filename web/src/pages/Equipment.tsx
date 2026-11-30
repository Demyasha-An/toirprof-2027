import { useQuery } from '@tanstack/react-query';
import type { ColumnDef } from '@tanstack/react-table';
import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';

import { equipment, references } from '@/api/endpoints';
import type { EquipmentShort } from '@/api/types';
import { StatusBadge } from '@/components/ui/Badge';
import { DataTable } from '@/components/ui/DataTable';
import { EmptyState, ErrorState } from '@/components/ui/Feedback';
import { Icon } from '@/components/ui/Icon';
import { Spinner } from '@/components/ui/Loading';
import { Modal } from '@/components/ui/Modal';
import { EQUIPMENT_STATUSES } from '@/lib/constants';
import { exportCsv } from '@/lib/export';
import { formatDate, formatDateTime, formatNumber } from '@/lib/format';
import { useDebouncedValue } from '@/lib/hooks';
import { toast } from '@/store/ui';

import detail from './detail.module.css';
import styles from './Equipment.module.css';

/** Критичность 1..5 → подпись и тон. */
function criticalityLabel(value: number): string {
  if (value >= 5) return '5 · критичная';
  if (value === 4) return '4 · высокая';
  if (value === 3) return '3 · средняя';
  if (value === 2) return '2 · низкая';
  return '1 · минимальная';
}

export function EquipmentPage(): JSX.Element {
  const [searchParams] = useSearchParams();
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('');
  const [workshopId, setWorkshopId] = useState('');
  const [includeRetired, setIncludeRetired] = useState(false);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const debouncedSearch = useDebouncedValue(search, 300);

  useEffect(() => {
    setSearch(searchParams.get('search') ?? '');
    setStatus(searchParams.get('status') ?? '');
    setWorkshopId(searchParams.get('workshopId') ?? '');
    // Переход из глобального поиска сразу открывает карточку конкретной единицы.
    const rawId = Number(searchParams.get('id'));
    if (Number.isInteger(rawId) && rawId > 0) setSelectedId(rawId);
  }, [searchParams]);

  const workshopsQuery = useQuery({
    queryKey: ['references', 'workshops'],
    queryFn: () => references.workshops(),
    staleTime: 10 * 60_000,
  });

  // Поиск выполняется на сервере (API: ILIKE по инв. номеру и названию),
  // поэтому находятся записи за пределами первой страницы.
  const listQuery = useQuery({
    queryKey: ['equipment', 'list', { status, workshopId, includeRetired, search: debouncedSearch }],
    queryFn: () =>
      equipment.list({
        status: status || undefined,
        workshopId: workshopId ? Number(workshopId) : undefined,
        includeRetired,
        search: debouncedSearch.trim() || undefined,
        pageSize: 100,
      }),
    // Не мигаем скелетоном на каждый ввод: держим предыдущий результат до ответа.
    placeholderData: (previous) => previous,
  });

  const all = listQuery.data?.items ?? [];

  const columns = useMemo<ColumnDef<EquipmentShort, unknown>[]>(
    () => [
      {
        id: 'inventoryNumber',
        accessorKey: 'inventoryNumber',
        header: 'Инв. №',
        size: 110,
        cell: ({ row }) => <span className={styles.number}>{row.original.inventoryNumber}</span>,
      },
      {
        id: 'name',
        accessorKey: 'name',
        header: 'Оборудование',
        size: 300,
        cell: ({ row }) => (
          <span className={styles.titleCell}>
            <span className={styles.title}>{row.original.name}</span>
            <span className={styles.subtitle}>{row.original.model ?? 'модель не указана'}</span>
          </span>
        ),
      },
      { id: 'status', accessorKey: 'status', header: 'Статус', size: 160, cell: ({ row }) => <StatusBadge value={row.original.status} /> },
      {
        id: 'workshopName',
        accessorKey: 'workshopName',
        header: 'Цех',
        size: 180,
        cell: ({ row }) => <span className={styles.muted}>{row.original.workshopName ?? '—'}</span>,
      },
      {
        id: 'criticality',
        accessorKey: 'criticality',
        header: 'Критичность',
        size: 140,
        cell: ({ row }) => (
          <span className={row.original.criticality >= 4 ? styles.critical : styles.muted}>
            {criticalityLabel(row.original.criticality)}
          </span>
        ),
      },
      {
        id: 'commissionDate',
        accessorKey: 'commissionDate',
        header: 'Ввод в эксплуатацию',
        size: 160,
        cell: ({ row }) => <span className={styles.muted}>{formatDate(row.original.commissionDate)}</span>,
      },
    ],
    [],
  );

  const handleExport = () => {
    if (all.length === 0) return;
    exportCsv<EquipmentShort>(
      `оборудование-${new Date().toISOString().slice(0, 10)}.csv`,
      [
        { key: 'inventoryNumber', title: 'Инв. номер', value: (row) => row.inventoryNumber },
        { key: 'name', title: 'Наименование', value: (row) => row.name },
        { key: 'model', title: 'Модель', value: (row) => row.model ?? '' },
        { key: 'status', title: 'Статус', value: (row) => row.status },
        { key: 'workshop', title: 'Цех', value: (row) => row.workshopName ?? '' },
        { key: 'criticality', title: 'Критичность', value: (row) => row.criticality },
        { key: 'commissionDate', title: 'Ввод в эксплуатацию', value: (row) => row.commissionDate },
      ],
      all,
    );
    const total = listQuery.data?.total ?? all.length;
    toast.success(
      'Выгрузка сформирована',
      total > all.length
        ? `CSV: ${all.length} из ${formatNumber(total)} записей (уточните поиск для полной выгрузки)`
        : `CSV: ${all.length} записей`,
    );
  };

  return (
    <div className="page">
      <header className="page-head">
        <div className="page-head__title">
          <h1>Оборудование</h1>
          <p className="page-head__hint">
            Парк предприятия: статусы, цеха, критичность. Карточка открывается по клику на строку.
          </p>
        </div>
        <div className="page-head__actions">
          <button type="button" className="btn" onClick={handleExport} disabled={all.length === 0}>
            <Icon name="download" size={15} />
            Экспорт CSV
          </button>
        </div>
      </header>

      <div className={styles.card}>
        <DataTable<EquipmentShort>
          data={all}
          columns={columns}
          loading={listQuery.isLoading}
          fetching={listQuery.isFetching}
          error={listQuery.error}
          onRetry={() => listQuery.refetch()}
          searchValue={search}
          onSearchChange={setSearch}
          searchPlaceholder="Название или инв. номер…"
          filters={
            <>
              <select
                className="select select--inline"
                value={status}
                onChange={(event) => setStatus(event.target.value)}
                aria-label="Фильтр по статусу"
              >
                <option value="">Все статусы</option>
                {EQUIPMENT_STATUSES.map((value) => (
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

              <label className={styles.checkbox}>
                <input
                  type="checkbox"
                  checked={includeRetired}
                  onChange={(event) => setIncludeRetired(event.target.checked)}
                />
                Списанные
              </label>
            </>
          }
          onRowClick={(row) => setSelectedId(row.id)}
          emptyTitle="Оборудование не найдено"
          emptyDescription="Проверьте фильтры или измените поисковый запрос."
          footerNote={
            listQuery.data
              ? listQuery.data.total > all.length
                ? `показано ${all.length} из ${formatNumber(listQuery.data.total)}`
                : `всего ${formatNumber(listQuery.data.total)} ед.`
              : undefined
          }
        />
      </div>

      <EquipmentModal id={selectedId} onClose={() => setSelectedId(null)} />
    </div>
  );
}

function EquipmentModal({ id, onClose }: { id: number | null; onClose: () => void }): JSX.Element {
  const detailQuery = useQuery({
    queryKey: ['equipment', 'detail', id],
    queryFn: () => equipment.get(id as number),
    enabled: id !== null,
  });

  const item = detailQuery.data;

  return (
    <Modal
      open={id !== null}
      onClose={onClose}
      size="lg"
      title={item ? `${item.inventoryNumber} · ${item.name}` : 'Оборудование'}
      subtitle={item?.model ?? undefined}
      footer={
        <button type="button" className="btn" onClick={onClose}>
          Закрыть
        </button>
      }
    >
      {detailQuery.error ? (
        <ErrorState error={detailQuery.error} onRetry={() => detailQuery.refetch()} />
      ) : detailQuery.isLoading || !item ? (
        <div style={{ padding: 24, display: 'flex', justifyContent: 'center' }}>
          <Spinner label="Загрузка карточки…" />
        </div>
      ) : (
        <>
          <div className={detail.chips} style={{ marginBottom: 16 }}>
            <StatusBadge value={item.status} />
            <span className="badge badge--neutral">Критичность: {criticalityLabel(item.criticality)}</span>
            {item.isDecommissioned && <span className="badge badge--muted">Выведено из эксплуатации</span>}
          </div>

          <dl className={detail.meta}>
            <div className={detail.metaItem}>
              <dt className={detail.metaLabel}>Цех</dt>
              <dd className={detail.metaValue}>{item.workshopName ?? '—'}</dd>
            </div>
            <div className={detail.metaItem}>
              <dt className={detail.metaLabel}>Модель</dt>
              <dd className={detail.metaValue}>{item.model ?? '—'}</dd>
            </div>
            <div className={detail.metaItem}>
              <dt className={detail.metaLabel}>Серийный номер</dt>
              <dd className={detail.metaValue}>{item.serialNumber ?? '—'}</dd>
            </div>
            <div className={detail.metaItem}>
              <dt className={detail.metaLabel}>Производитель</dt>
              <dd className={detail.metaValue}>{item.manufacturer ?? '—'}</dd>
            </div>
            <div className={detail.metaItem}>
              <dt className={detail.metaLabel}>Ввод в эксплуатацию</dt>
              <dd className={detail.metaValue}>{formatDate(item.commissionDate)}</dd>
            </div>
            <div className={detail.metaItem}>
              <dt className={detail.metaLabel}>Гарантия до</dt>
              <dd className={detail.metaValue}>{item.warrantyUntil ? formatDate(item.warrantyUntil) : '—'}</dd>
            </div>
            <div className={detail.metaItem}>
              <dt className={detail.metaLabel}>Начало учёта</dt>
              <dd className={detail.metaValue}>{formatDate(item.startDate)}</dd>
            </div>
            <div className={detail.metaItem}>
              <dt className={detail.metaLabel}>Обновлено</dt>
              <dd className={detail.metaValue}>{formatDateTime(item.updatedAt)}</dd>
            </div>
          </dl>

          {item.notes && (
            <div className={detail.section}>
              <p className={detail.sectionTitle}>Примечания</p>
              <p className={detail.text}>{item.notes}</p>
            </div>
          )}

          <div className={detail.section}>
            <p className={detail.sectionTitle}>История статусов</p>
            {item.statusHistory.length === 0 ? (
              <EmptyState title="История статусов пуста" compact icon="info" />
            ) : (
              <ol className={detail.timeline}>
                {item.statusHistory.map((entry) => (
                  <li key={entry.id} className={detail.timelineItem}>
                    <p className={detail.timelineText}>{entry.status}</p>
                    <p className={detail.timelineTime}>
                      {formatDateTime(entry.changedAt)}
                      {entry.reason ? ` · ${entry.reason}` : ''}
                    </p>
                  </li>
                ))}
              </ol>
            )}
          </div>

          <div className={detail.section}>
            <p className={detail.sectionTitle}>Заявки по оборудованию</p>
            {item.workOrders.length === 0 ? (
              <EmptyState title="Заявок нет" compact icon="orders" />
            ) : (
              <table className={detail.miniTable}>
                <thead>
                  <tr>
                    <th>Номер</th>
                    <th>Тема</th>
                    <th>Статус</th>
                    <th>План</th>
                  </tr>
                </thead>
                <tbody>
                  {item.workOrders.map((order) => (
                    <tr key={order.id}>
                      <td className={styles.number}>{order.number}</td>
                      <td>{order.title}</td>
                      <td>
                        <StatusBadge value={order.status} />
                      </td>
                      <td>{order.plannedStart ? formatDate(order.plannedStart) : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </>
      )}
    </Modal>
  );
}
