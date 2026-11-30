/**
 * Универсальная таблица дизайн-системы на TanStack Table.
 *
 * Умеет: сортировку по клику на заголовок, пагинацию 25/50/100, поиск,
 * серверный или клиентский режим, скелетон загрузки, пустое состояние,
 * обработку ошибок API и открытие строки.
 */

import {
  flexRender,
  getCoreRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type SortingState,
} from '@tanstack/react-table';
import { useEffect, useMemo, useState, type ReactNode } from 'react';

import { PAGE_SIZES } from '@/lib/constants';
import { formatNumber } from '@/lib/format';
import { useOnlineStatus } from '@/lib/network';

import { EmptyState, ErrorState, OfflineState } from './Feedback';
import { Icon } from './Icon';
import { SkeletonTable } from './Loading';

import styles from './DataTable.module.css';

export type PaginationConfig =
  | { mode: 'client'; initialPageSize?: number }
  | {
      mode: 'server';
      pageIndex: number;
      pageSize: number;
      total: number;
      onPageChange: (pageIndex: number) => void;
      onPageSizeChange: (pageSize: number) => void;
    };

export type SortingConfig =
  | { mode: 'client' }
  | {
      mode: 'server';
      sorting: SortingState;
      onSortingChange: (sorting: SortingState) => void;
    };

/** CSS-класс из meta колонки (адаптивное скрытие столбцов). */
function columnClass(meta: unknown): string | undefined {
  return (meta as { className?: string } | undefined)?.className;
}

interface DataTableProps<T> {
  data: T[];
  columns: ColumnDef<T, unknown>[];
  /** Клиентская или серверная пагинация/сортировка. */
  pagination?: PaginationConfig;
  sorting?: SortingConfig;
  loading?: boolean;
  /** Фоновое обновление: показываем тонкую полосу прогресса. */
  fetching?: boolean;
  error?: unknown;
  onRetry?: () => void;
  emptyTitle?: string;
  emptyDescription?: string;
  emptyAction?: ReactNode;
  /** Поле поиска в тулбаре. */
  searchValue?: string;
  onSearchChange?: (value: string) => void;
  searchPlaceholder?: string;
  filters?: ReactNode;
  actions?: ReactNode;
  onRowClick?: (row: T) => void;
  rowClassName?: (row: T) => string;
  /** Подпись внизу слева (например, период данных). */
  footerNote?: ReactNode;
  dense?: boolean;
  caption?: string;
}

export function DataTable<T>({
  data,
  columns,
  pagination = { mode: 'client' },
  sorting = { mode: 'client' },
  loading = false,
  fetching = false,
  error,
  onRetry,
  emptyTitle = 'Данных нет',
  emptyDescription,
  emptyAction,
  searchValue,
  onSearchChange,
  searchPlaceholder = 'Поиск…',
  filters,
  actions,
  onRowClick,
  rowClassName,
  footerNote,
  dense = false,
  caption,
}: DataTableProps<T>): JSX.Element {
  const serverPagination = pagination.mode === 'server';
  const serverSorting = sorting.mode === 'server';
  const online = useOnlineStatus();

  const [clientPageIndex, setClientPageIndex] = useState(0);
  const [clientPageSize, setClientPageSize] = useState(
    pagination.mode === 'client' ? (pagination.initialPageSize ?? 25) : 25,
  );
  const [clientSorting, setClientSorting] = useState<SortingState>([]);

  const pageSize = serverPagination ? pagination.pageSize : clientPageSize;
  const total = serverPagination ? pagination.total : data.length;
  const maxPageIndex = Math.max(0, Math.ceil(total / pageSize) - 1);
  const rawPageIndex = serverPagination ? pagination.pageIndex : clientPageIndex;
  const pageIndex = Math.min(rawPageIndex, maxPageIndex);

  const activeSorting = serverSorting ? sorting.sorting : clientSorting;
  const handleSortingChange = (next: SortingState) => {
    if (serverSorting) {
      sorting.onSortingChange(next);
    } else {
      setClientSorting(next);
      setClientPageIndex(0);
    }
  };

  const handlePageIndexChange = (next: number) => {
    if (serverPagination) pagination.onPageChange(next);
    else setClientPageIndex(next);
  };

  const handlePageSizeChange = (next: number) => {
    if (serverPagination) pagination.onPageSizeChange(next);
    else setClientPageSize(next);
    if (serverPagination) pagination.onPageChange(0);
    else setClientPageIndex(0);
  };

  const table = useReactTable({
    data,
    columns,
    state: {
      sorting: activeSorting,
      pagination: { pageIndex, pageSize },
    },
    manualPagination: serverPagination,
    manualSorting: serverSorting,
    pageCount: serverPagination ? Math.max(1, Math.ceil(total / pageSize)) : undefined,
    onSortingChange: (updater) => {
      const next =
        typeof updater === 'function' ? updater(activeSorting) : updater;
      handleSortingChange(next);
    },
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: serverSorting ? undefined : getSortedRowModel(),
    getPaginationRowModel: serverPagination ? undefined : getPaginationRowModel(),
  });

  // После смены фильтров клиентская страница может «уехать» за пределы данных.
  useEffect(() => {
    if (!serverPagination && clientPageIndex > maxPageIndex) setClientPageIndex(maxPageIndex);
  }, [clientPageIndex, maxPageIndex, serverPagination]);

  const rows = table.getRowModel().rows;
  const firstRow = total === 0 ? 0 : pageIndex * pageSize + 1;
  const lastRow = Math.min((pageIndex + 1) * pageSize, total);
  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  const columnCount = useMemo(() => columns.length, [columns]);

  return (
    <div className={styles.wrap}>
      {(onSearchChange || filters || actions) && (
        <div className={styles.toolbar}>
          {onSearchChange && (
            <label className={styles.search}>
              <Icon name="search" size={15} />
              <input
                className={styles.searchInput}
                type="search"
                value={searchValue ?? ''}
                onChange={(event) => onSearchChange(event.target.value)}
                placeholder={searchPlaceholder}
                aria-label="Поиск по таблице"
              />
            </label>
          )}
          {filters && <div className={styles.filters}>{filters}</div>}
          <div className={styles.spacer} />
          {actions}
        </div>
      )}

      {fetching && !loading && <div className={styles.progress} aria-hidden="true" />}

      {error && rows.length > 0 && !loading ? (
        <div className={styles.statePad}>
          <ErrorState error={error} onRetry={onRetry} compact />
        </div>
      ) : null}

      {error && rows.length === 0 ? (
        <div className={styles.statePad}>
          <ErrorState error={error} onRetry={onRetry} compact />
        </div>
      ) : !online && rows.length === 0 ? (
        <div className={styles.statePad}>
          <OfflineState onRetry={onRetry} compact />
        </div>
      ) : loading ? (
        <SkeletonTable rows={8} columns={Math.min(columnCount, 6)} />
      ) : rows.length === 0 ? (
        <EmptyState title={emptyTitle} description={emptyDescription} action={emptyAction} />
      ) : (
        <div className={['scroll-thin', styles.scroll].join(' ')}>
          <table className={[styles.table, dense ? styles.dense : ''].join(' ')}>
            {caption && <caption className="sr-only">{caption}</caption>}
            <thead>
              {table.getHeaderGroups().map((group) => (
                <tr key={group.id}>
                  {group.headers.map((header) => {
                    const canSort = header.column.getCanSort();
                    const sorted = header.column.getIsSorted();
                    return (
                      <th
                        key={header.id}
                        scope="col"
                        style={{ width: header.column.columnDef.size }}
                        className={columnClass(header.column.columnDef.meta)}
                        aria-sort={
                          sorted === 'asc' ? 'ascending' : sorted === 'desc' ? 'descending' : undefined
                        }
                      >
                        {header.isPlaceholder ? null : canSort ? (
                          <button
                            type="button"
                            className={styles.sortButton}
                            onClick={header.column.getToggleSortingHandler()}
                            title="Сортировать по столбцу"
                          >
                            {flexRender(header.column.columnDef.header, header.getContext())}
                            <span className={styles.sortIcon} aria-hidden="true">
                              <Icon
                                name={
                                  sorted === 'asc'
                                    ? 'arrow-up'
                                    : sorted === 'desc'
                                      ? 'arrow-down'
                                      : 'minus'
                                }
                                size={12}
                                strokeWidth={2.2}
                              />
                            </span>
                          </button>
                        ) : (
                          flexRender(header.column.columnDef.header, header.getContext())
                        )}
                      </th>
                    );
                  })}
                </tr>
              ))}
            </thead>
            <tbody>
              {rows.map((row) => {
                const clickable = Boolean(onRowClick);
                return (
                  <tr
                    key={row.id}
                    className={[
                      clickable ? styles.clickable : '',
                      rowClassName?.(row.original) ?? '',
                    ]
                      .filter(Boolean)
                      .join(' ')}
                    onClick={clickable ? () => onRowClick?.(row.original) : undefined}
                    tabIndex={clickable ? 0 : undefined}
                    onKeyDown={
                      clickable
                        ? (event) => {
                            if (event.key === 'Enter' || event.key === ' ') {
                              event.preventDefault();
                              onRowClick?.(row.original);
                            }
                          }
                        : undefined
                    }
                  >
                    {row.getVisibleCells().map((cell) => (
                      <td key={cell.id} className={columnClass(cell.column.columnDef.meta)}>
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <div className={styles.footer}>
        <span className={styles.range}>
          {total === 0 ? 'Нет записей' : `${formatNumber(firstRow)}–${formatNumber(lastRow)} из ${formatNumber(total)}`}
          {footerNote && <span className={styles.note}>{footerNote}</span>}
        </span>

        <div className={styles.pager}>
          <label className={styles.pageSize}>
            <span>Строк:</span>
            <select
              className={styles.pageSizeSelect}
              value={pageSize}
              onChange={(event) => handlePageSizeChange(Number(event.target.value))}
              aria-label="Размер страницы"
            >
              {PAGE_SIZES.map((size) => (
                <option key={size} value={size}>
                  {size}
                </option>
              ))}
            </select>
          </label>

          <div className={styles.pages}>
            <button
              type="button"
              className="btn btn--sm btn--icon"
              onClick={() => handlePageIndexChange(0)}
              disabled={pageIndex === 0}
              aria-label="Первая страница"
            >
              <Icon name="chevron-left" size={14} />
              <Icon name="chevron-left" size={14} />
            </button>
            <button
              type="button"
              className="btn btn--sm btn--icon"
              onClick={() => handlePageIndexChange(pageIndex - 1)}
              disabled={pageIndex === 0}
              aria-label="Предыдущая страница"
            >
              <Icon name="chevron-left" size={14} />
            </button>
            <span className={styles.pageLabel}>
              {pageIndex + 1} / {totalPages}
            </span>
            <button
              type="button"
              className="btn btn--sm btn--icon"
              onClick={() => handlePageIndexChange(pageIndex + 1)}
              disabled={pageIndex >= totalPages - 1}
              aria-label="Следующая страница"
            >
              <Icon name="chevron-right" size={14} />
            </button>
            <button
              type="button"
              className="btn btn--sm btn--icon"
              onClick={() => handlePageIndexChange(totalPages - 1)}
              disabled={pageIndex >= totalPages - 1}
              aria-label="Последняя страница"
            >
              <Icon name="chevron-right" size={14} />
              <Icon name="chevron-right" size={14} />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
