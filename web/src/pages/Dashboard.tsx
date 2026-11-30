import { useQuery } from '@tanstack/react-query';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';

import { analytics, dashboard, schedule, workOrders } from '@/api/endpoints';
import type { NamedSlice, TrendPoint } from '@/api/types';
import { BarCard } from '@/components/charts/BarCard';
import type { KpiTrend } from '@/components/charts/KpiCard';
import { KpiCard, KpiDetail } from '@/components/charts/KpiCard';
import { LineCard } from '@/components/charts/LineCard';
import { PieCard } from '@/components/charts/PieCard';
import { Badge, StatusBadge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import { EmptyState, ErrorState } from '@/components/ui/Feedback';
import { Icon } from '@/components/ui/Icon';
import { SkeletonTable } from '@/components/ui/Loading';
import { DASHBOARD_REFRESH_MS } from '@/lib/constants';
import {
  daysAgo,
  daysLeftLabel,
  formatCount,
  formatDate,
  formatDateTime,
  formatHours,
  formatNumber,
  formatPercent,
  percentChange,
  toIsoDate,
} from '@/lib/format';
import { pushToast } from '@/store/ui';

import styles from './Dashboard.module.css';

const ACTIVE_ORDER_STATUSES = new Set(['Создана', 'Назначена', 'В работе', 'Ожидает материалов']);

const PERIOD_OPTIONS = [
  { value: 30, label: '30 дней' },
  { value: 90, label: '90 дней' },
  { value: 365, label: '12 месяцев' },
] as const;

interface DatedPoint {
  period: string;
}

/** Сумма значений окна [startIso, endIso) по точкам временного ряда. */
function sumWindow<T extends DatedPoint>(
  points: T[],
  getValue: (point: T) => number,
  startIso: string,
  endIso: string,
): number {
  return points
    .filter((point) => point.period >= startIso && point.period < endIso)
    .reduce((sum, point) => sum + getValue(point), 0);
}

function buildTrend(
  current: number,
  previous: number,
  label: string,
  positiveIsGood = true,
): KpiTrend {
  const value = percentChange(current, previous);
  if (value === null) {
    return { value: null, direction: 'flat', label: `${label}: нет базы сравнения`, positiveIsGood };
  }
  const direction = value > 0.5 ? 'up' : value < -0.5 ? 'down' : 'flat';
  return { value, direction, label, positiveIsGood };
}

/** Нет данных за прошлый период — честная нейтральная индикация тренда. */
function noTrend(label: string): KpiTrend {
  return { value: null, direction: 'flat', label, positiveIsGood: true };
}

/** 7 последних дней против предыдущих 7 — короткое окно для тренда KPI. */
function trendFor<T extends DatedPoint>(
  points: T[],
  getValue: (point: T) => number,
  label: string,
  positiveIsGood = true,
): KpiTrend {
  const start = daysAgo(7);
  const prevStart = daysAgo(14);
  const current = sumWindow(points, getValue, start, '9999-12-31');
  const previous = sumWindow(points, getValue, prevStart, start);
  return buildTrend(current, previous, label, positiveIsGood);
}

export function DashboardPage(): JSX.Element {
  const navigate = useNavigate();
  const [refreshing, setRefreshing] = useState(false);
  const [days, setDays] = useState<number>(30);
  /** Авторасширение периода, если в выбранном окне нет завершённых работ. */
  const [autoWidened, setAutoWidened] = useState(false);
  /** Пользователь вручную выбрал период — авто-расширение больше не применяем. */
  const [periodTouched, setPeriodTouched] = useState(false);

  const effectiveDays = autoWidened ? 365 : days;
  const dateFrom = daysAgo(effectiveDays);
  const dateTo = toIsoDate(new Date());
  const granularity = effectiveDays <= 31 ? 'day' : effectiveDays <= 120 ? 'week' : 'month';

  const summaryQuery = useQuery({
    queryKey: ['dashboard', 'summary', effectiveDays],
    queryFn: () => dashboard.summary({ dateFrom, dateTo }),
    refetchInterval: DASHBOARD_REFRESH_MS,
  });

  const analyticsQuery = useQuery({
    queryKey: ['dashboard', 'analytics', effectiveDays, granularity],
    queryFn: () => analytics.report({ dateFrom, dateTo, period: granularity }),
    refetchInterval: DASHBOARD_REFRESH_MS,
  });

  const downtimeQuery = useQuery({
    queryKey: ['dashboard', 'downtime', effectiveDays],
    queryFn: () => analytics.downtime({ dateFrom, dateTo, period: granularity }),
    refetchInterval: DASHBOARD_REFRESH_MS,
  });

  const ordersQuery = useQuery({
    queryKey: ['dashboard', 'orders'],
    queryFn: () => workOrders.list({ page: 1, pageSize: 10, sort: 'createdAt', order: 'desc' }),
    refetchInterval: DASHBOARD_REFRESH_MS,
  });

  const overdueQuery = useQuery({
    queryKey: ['notifications', 'overdue'],
    queryFn: () => schedule.overdue(),
    refetchInterval: DASHBOARD_REFRESH_MS,
  });

  const criticalQuery = useQuery({
    queryKey: ['dashboard', 'critical'],
    queryFn: () => workOrders.list({ priority: 'Критический', pageSize: 20, sort: 'createdAt', order: 'desc' }),
    refetchInterval: DASHBOARD_REFRESH_MS,
  });

  // В демо-базе за последние 30 дней может не быть завершённых работ: тогда
  // автоматически показываем год — с явной пометкой в шапке и кнопкой возврата.
  useEffect(() => {
    if (periodTouched || autoWidened || days !== 30) return;
    const report = analyticsQuery.data;
    const downtimeReport = downtimeQuery.data;
    if (!report || !downtimeReport) return;
    const noCompletedWork = report.trend.every((point) => point.completed === 0);
    const noDowntime = downtimeReport.topEquipment.length === 0;
    if (noCompletedWork && noDowntime) setAutoWidened(true);
  }, [analyticsQuery.data, downtimeQuery.data, autoWidened, days, periodTouched]);

  const summary = summaryQuery.data;
  const report = analyticsQuery.data;
  const downtime = downtimeQuery.data;

  const refresh = useCallback(async () => {
    setRefreshing(true);
    try {
      await Promise.all([
        summaryQuery.refetch(),
        analyticsQuery.refetch(),
        downtimeQuery.refetch(),
        ordersQuery.refetch(),
        overdueQuery.refetch(),
        criticalQuery.refetch(),
      ]);
      pushToast({ kind: 'success', title: 'Данные обновлены', description: formatDateTime(new Date().toISOString()) });
    } catch {
      pushToast({ kind: 'error', title: 'Не удалось обновить', description: 'Проверьте соединение с API.' });
    } finally {
      setRefreshing(false);
    }
  }, [summaryQuery, analyticsQuery, downtimeQuery, ordersQuery, overdueQuery, criticalQuery]);

  const trendPoints: TrendPoint[] = useMemo(() => report?.trend ?? [], [report]);
  const downtimePoints = useMemo(
    () => (downtime?.timeline ?? []).map((point) => ({ period: point.period, downtimeHours: point.downtimeHours })),
    [downtime],
  );

  const periodCreated = trendPoints.reduce((sum, point) => sum + point.created, 0);
  const periodCompleted = trendPoints.reduce((sum, point) => sum + point.completed, 0);
  const periodDowntime = downtimePoints.reduce((sum, point) => sum + point.downtimeHours, 0);
  const dayGranularity = granularity === 'day';

  const statusSlices = summary?.byStatus ?? [];
  const workshopSlices = (report?.ordersByWorkshop?.length ? report.ordersByWorkshop : summary?.byWorkshop) ?? [];
  const prioritySlices = summary?.byPriority ?? [];

  const lastUpdated = summaryQuery.dataUpdatedAt ? new Date(summaryQuery.dataUpdatedAt) : null;
  const periodLabel = summary ? `${formatDate(summary.periodFrom)} — ${formatDate(summary.periodTo)}` : '';
  const periodWord = effectiveDays === 30 ? 'за 30 дней' : effectiveDays === 90 ? 'за 90 дней' : 'за 12 месяцев';

  const violations = useMemo(() => {
    const items: Array<{
      key: string;
      title: string;
      subtitle: string;
      metric: string;
      tone: 'danger' | 'warning';
      onClick: () => void;
    }> = [];

    for (const entry of overdueQuery.data ?? []) {
      items.push({
        key: `schedule-${entry.id}`,
        title: `${entry.equipmentName ?? 'Оборудование'} — ${entry.maintenanceTypeName ?? 'ТО'}`,
        subtitle: `План ${formatDate(entry.plannedDate)} · ${entry.workshopName ?? '—'}`,
        metric: entry.daysLeft !== null ? daysLeftLabel(entry.daysLeft) : 'просрочено',
        tone: 'danger',
        onClick: () => navigate('/schedule?status=Просрочено'),
      });
    }

    for (const order of criticalQuery.data?.items ?? []) {
      if (!ACTIVE_ORDER_STATUSES.has(order.status)) continue;
      items.push({
        key: `order-${order.id}`,
        title: `${order.number} — ${order.title}`,
        subtitle: `${order.equipmentName ?? '—'} · ${order.status}`,
        metric: 'Критический',
        tone: 'warning',
        onClick: () => navigate(`/work-orders?search=${encodeURIComponent(order.number)}`),
      });
    }

    return items.slice(0, 6);
  }, [overdueQuery.data, criticalQuery.data, navigate]);

  const kpiLoading = summaryQuery.isLoading && !summary;
  const kpiError = summaryQuery.error;

  const openWorkOrders = (params: Record<string, string>) => {
    const search = new URLSearchParams(params).toString();
    navigate(`/work-orders${search ? `?${search}` : ''}`);
  };

  return (
    <div className="page">
      <header className="page-head">
        <div className="page-head__title">
          <h1>Дашборд</h1>
          <p className="page-head__hint">
            {periodLabel ? <>Период: {periodLabel} · </> : null}
            автообновление каждые 60 с
            {lastUpdated && <> · обновлено {lastUpdated.toLocaleTimeString('ru-RU')}</>}
          </p>
        </div>
        <div className="page-head__actions">
          <label className={styles.periodPicker}>
            <Icon name="calendar" size={14} />
            <select
              className={styles.periodSelect}
              value={effectiveDays}
              onChange={(event) => {
                setPeriodTouched(true);
                setAutoWidened(false);
                setDays(Number(event.target.value));
              }}
              aria-label="Период дашборда"
            >
              {PERIOD_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
          <button type="button" className="btn" onClick={() => navigate('/analytics')}>
            <Icon name="analytics" size={15} />
            Аналитика
          </button>
          <button type="button" className="btn btn--primary" onClick={refresh} disabled={refreshing}>
            {refreshing ? (
              <span className="btn__spinner" aria-hidden="true" />
            ) : (
              <Icon name="refresh" size={15} />
            )}
            Обновить
          </button>
        </div>
      </header>

      {autoWidened && (
        <div className={styles.notice}>
          <Icon name="info" size={15} />
          <span>
            За последние 30 дней заявок не было — автоматически показан период «12 месяцев».
          </span>
          <button
            type="button"
            className="btn btn--sm"
            onClick={() => {
              setPeriodTouched(true);
              setAutoWidened(false);
              setDays(30);
            }}
          >
            Вернуть 30 дней
          </button>
        </div>
      )}

      {kpiError && <ErrorState error={kpiError} onRetry={() => summaryQuery.refetch()} />}

      {/* 6 карточек KPI с трендами */}
      <section className={styles.kpiGrid} aria-label="Ключевые показатели">
        <KpiCard
          title="Оборудование"
          value={!summary ? '—' : formatNumber(summary.totalEquipment)}
          unit="ед."
          icon="equipment"
          tone="blue"
          loading={kpiLoading}
          hint="всего в парке"
          trend={noTrend('Показатель парка не сравнивается по периодам')}
          onClick={() => navigate('/equipment')}
          detail={
            summary ? (
              <KpiDetail
                items={[
                  { label: 'в ремонте', value: summary.inRepair },
                  { label: 'в простое', value: summary.inIdle },
                ]}
              />
            ) : undefined
          }
        />

        <KpiCard
          title="Активные заявки"
          value={!summary ? '—' : formatNumber(summary.activeOrders)}
          unit="шт."
          icon="orders"
          tone="violet"
          loading={kpiLoading}
          hint={summary ? `создано сегодня: ${summary.ordersToday}` : ''}
          trend={
            dayGranularity
              ? trendFor(trendPoints, (point) => point.created, 'Создано за 7 дней к предыдущим 7', false)
              : noTrend('Тренд доступен на периоде «30 дней»')
          }
          onClick={() => openWorkOrders({})}
          detail={
            summary ? (
              <KpiDetail
                items={[
                  { label: 'аварийных, %', value: formatPercent(summary.emergencyShare, 0) },
                  { label: 'материалы', value: `${formatNumber(summary.totalMaterialCost)} ₽` },
                ]}
              />
            ) : undefined
          }
        />

        <KpiCard
          title="Выполнено заявок"
          value={!report ? '—' : formatNumber(periodCompleted)}
          unit="шт."
          icon="check"
          tone="green"
          loading={kpiLoading}
          hint={`${periodWord} · создано ${formatNumber(periodCreated)}`}
          trend={
            dayGranularity
              ? trendFor(trendPoints, (point) => point.completed, 'Выполнено за 7 дней к предыдущим 7', true)
              : noTrend('Тренд доступен на периоде «30 дней»')
          }
          onClick={() => openWorkOrders({ status: 'Выполнена' })}
        />

        <KpiCard
          title="Простои"
          value={!downtime ? '—' : formatHours(periodDowntime, 0)}
          icon="clock"
          tone="red"
          loading={kpiLoading}
          hint="суммарно по парку"
          trend={
            dayGranularity
              ? trendFor(downtimePoints, (point) => point.downtimeHours, 'Простои за 7 дней к предыдущим 7', false)
              : noTrend('Тренд доступен на периоде «30 дней»')
          }
          onClick={() => navigate('/analytics')}
        />

        <KpiCard
          title="Среднее время"
          value={!summary ? '—' : formatNumber(summary.averageCompletionHours, 1)}
          unit="ч"
          icon="refresh"
          tone="amber"
          loading={kpiLoading}
          hint="от старта до завершения"
          trend={noTrend('Нет базы сравнения за прошлый период')}
          onClick={() => navigate('/analytics')}
        />

        <KpiCard
          title="Выполнение ТО"
          value={!summary ? '—' : formatPercent(summary.maintenancePlanPercent, 1)}
          icon="calendar"
          tone="teal"
          loading={kpiLoading}
          hint="план графика ТО"
          trend={noTrend('Нет базы сравнения за прошлый период')}
          onClick={() => navigate('/schedule')}
        />
      </section>

      {/* Графики: 2 круговые + линейный */}
      <div className="grid-12">
        <div className="col-3">
          <PieCard
            title="Распределение оборудования по статусам"
            subtitle="клик по сектору — переход к парку"
            data={statusSlices.map((slice: NamedSlice) => ({
              id: slice.id,
              label: slice.label,
              value: slice.value,
              percent: slice.percent,
            }))}
            loading={summaryQuery.isLoading}
            error={summaryQuery.error}
            onRetry={() => summaryQuery.refetch()}
            onSliceClick={(slice) =>
              navigate(`/equipment?status=${encodeURIComponent(slice.label)}`)
            }
            formatValue={(value) => `${formatNumber(value)} ед.`}
          />
        </div>

        <div className="col-3">
          <PieCard
            title="Заявки по цехам"
            subtitle={`${periodWord} · клик — заявки цеха`}
            data={workshopSlices.map((slice: NamedSlice) => ({
              id: slice.id,
              label: slice.label,
              value: slice.value,
              percent: slice.percent,
            }))}
            loading={analyticsQuery.isLoading}
            error={analyticsQuery.error}
            onRetry={() => analyticsQuery.refetch()}
            onSliceClick={(slice) =>
              navigate(
                slice.id
                  ? `/work-orders?workshopId=${slice.id}`
                  : `/work-orders?search=${encodeURIComponent(slice.label)}`,
              )
            }
            formatValue={(value) => `${formatNumber(value)} шт.`}
            emptyText="За период не было заявок по цехам"
          />
        </div>

        <div className="col-6">
          <LineCard
            title="Динамика заявок"
            subtitle={`${periodWord} · клик по точке — заявки дня`}
            data={trendPoints}
            loading={analyticsQuery.isLoading}
            error={analyticsQuery.error}
            onRetry={() => analyticsQuery.refetch()}
            height={252}
            onPointClick={(period) =>
              navigate(`/work-orders?dateFrom=${period}&dateTo=${period}`)
            }
            emptyText="За выбранный период заявок не создавалось"
          />
        </div>
      </div>

      {/* Топ-5 простоев, приоритеты и нарушения */}
      <div className="grid-12">
        <div className="col-6">
          <BarCard
            title="Топ-5 оборудования по простоям"
            subtitle={`часы простоя ${periodWord}`}
            data={(downtime?.topEquipment ?? []).map((item) => ({
              id: item.equipmentId,
              label: item.inventoryNumber,
              value: item.totalDowntimeHours,
              meta: `${formatCount(item.ordersCount, ['заявка', 'заявки', 'заявок'])} · ${item.name}`,
            }))}
            orientation="horizontal"
            valueName="Простой, ч"
            formatValue={(value) => formatHours(value, 0)}
            loading={downtimeQuery.isLoading}
            error={downtimeQuery.error}
            onRetry={() => downtimeQuery.refetch()}
            onBarClick={(item) => navigate(`/equipment?search=${encodeURIComponent(item.label)}`)}
            emptyText="Простоев за период не зафиксировано"
            height={236}
          />
        </div>

        <div className="col-6">
          <BarCard
            title="Заявки по приоритетам"
            subtitle={periodWord}
            data={prioritySlices.map((slice: NamedSlice) => ({
              label: slice.label,
              value: slice.value,
              color:
                slice.label === 'Критический'
                  ? '#b91c1c'
                  : slice.label === 'Высокий'
                    ? '#f59e0b'
                    : slice.label === 'Средний'
                      ? '#2563eb'
                      : '#94a3b8',
            }))}
            valueName="Заявки"
            formatValue={(value) => `${formatNumber(value)} шт.`}
            loading={summaryQuery.isLoading}
            error={summaryQuery.error}
            onRetry={() => summaryQuery.refetch()}
            onBarClick={(item) => openWorkOrders({ priority: item.label })}
            emptyText="Активных заявок нет"
            height={236}
          />
        </div>

        <div className="col-12">
          <Card
            title="Нарушения и просрочки"
            subtitle="требуют внимания"
            flush
            actions={
              <button
                type="button"
                className="btn btn--ghost btn--sm"
                onClick={() => navigate('/schedule?status=Просрочено')}
              >
                Все
                <Icon name="chevron-right" size={13} />
              </button>
            }
          >
            {overdueQuery.isLoading ? (
              <div style={{ padding: 12 }}>
                <SkeletonTable rows={3} columns={2} />
              </div>
            ) : violations.length === 0 ? (
              <EmptyState
                title="Нарушений нет"
                description="Просроченных работ графика ТО и критических заявок не обнаружено."
                icon="check"
                compact
              />
            ) : (
              <ul className={styles.violations}>
                {violations.map((item) => (
                  <li key={item.key}>
                    <button type="button" className={styles.violation} onClick={item.onClick}>
                      <span
                        className={[styles.violationIcon, item.tone === 'danger' ? styles.danger : styles.warning].join(' ')}
                        aria-hidden="true"
                      >
                        <Icon name="alert" size={14} />
                      </span>
                      <span className={styles.violationText}>
                        <span className={styles.violationTitle}>{item.title}</span>
                        <span className={styles.violationSub}>{item.subtitle}</span>
                      </span>
                      <Badge tone={item.tone} plain>
                        {item.metric}
                      </Badge>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>

      {/* Последние заявки */}
      <div className="grid-12">
        <div className="col-12">
          <Card
            title="Последние заявки"
            subtitle={ordersQuery.data ? `всего ${formatCount(ordersQuery.data.total, ['заявка', 'заявки', 'заявок'])}` : undefined}
            flush
            actions={
              <button
                type="button"
                className="btn btn--ghost btn--sm"
                onClick={() => openWorkOrders({})}
              >
                Все заявки
                <Icon name="chevron-right" size={13} />
              </button>
            }
          >
            {ordersQuery.error ? (
              <div style={{ padding: 12 }}>
                <ErrorState error={ordersQuery.error} onRetry={() => ordersQuery.refetch()} compact />
              </div>
            ) : ordersQuery.isLoading ? (
              <SkeletonTable rows={6} columns={6} />
            ) : (ordersQuery.data?.items.length ?? 0) === 0 ? (
              <EmptyState title="Заявок пока нет" description="Созданные заявки появятся здесь." icon="orders" compact />
            ) : (
              <div className={['scroll-thin', styles.tableScroll].join(' ')}>
                <table className={styles.table}>
                  <thead>
                    <tr>
                      <th scope="col">Номер</th>
                      <th scope="col">Заявка / оборудование</th>
                      <th scope="col">Статус</th>
                      <th scope="col">Приоритет</th>
                      <th scope="col" className={styles.optional}>
                        План
                      </th>
                      <th scope="col" className={styles.optional}>
                        Создана
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {ordersQuery.data?.items.map((order) => (
                      <tr
                        key={order.id}
                        className={styles.orderRow}
                        onClick={() => openWorkOrders({ search: order.number })}
                        tabIndex={0}
                        onKeyDown={(event) => {
                          if (event.key === 'Enter') openWorkOrders({ search: order.number });
                        }}
                      >
                        <td className={styles.number}>{order.number}</td>
                        <td>
                          <span className={styles.orderTitle}>{order.title}</span>
                          <span className={styles.orderSub}>
                            {order.equipmentName ?? '—'}
                            {order.workshopName ? ` · ${order.workshopName}` : ''}
                          </span>
                        </td>
                        <td>
                          <StatusBadge value={order.status} />
                        </td>
                        <td>
                          <StatusBadge value={order.priority} />
                        </td>
                        <td className={['nowrap', styles.optional].join(' ')}>
                          {order.plannedStart ? formatDate(order.plannedStart) : '—'}
                          {order.plannedEnd ? ` — ${formatDate(order.plannedEnd)}` : ''}
                        </td>
                        <td className={['nowrap', 'muted', styles.optional].join(' ')}>
                          {formatDate(order.createdAt)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
