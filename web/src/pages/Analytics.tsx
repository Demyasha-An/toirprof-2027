import { useQuery } from '@tanstack/react-query';
import type { ColumnDef } from '@tanstack/react-table';
import { useMemo, useRef, useState } from 'react';

import { analytics, references } from '@/api/endpoints';
import type { CrewEfficiency } from '@/api/types';
import { BarCard } from '@/components/charts/BarCard';
import { LineCard } from '@/components/charts/LineCard';
import { PieCard } from '@/components/charts/PieCard';
import { Card } from '@/components/ui/Card';
import { DataTable } from '@/components/ui/DataTable';
import { Icon } from '@/components/ui/Icon';
import { exportCsv, exportSvgAsPng } from '@/lib/export';
import {
  formatCount,
  formatDate,
  formatHours,
  formatMoney,
  formatNumber,
  formatPercent,
  formatShortDate,
  toIsoDate,
} from '@/lib/format';
import { toast } from '@/store/ui';

import styles from './Analytics.module.css';

type Period = 'day' | 'week' | 'month';

function PngButton({ target, name }: { target: React.RefObject<HTMLDivElement>; name: string }): JSX.Element {
  const [busy, setBusy] = useState(false);
  return (
    <button
      type="button"
      className="btn btn--ghost btn--sm"
      title="Скачать график в PNG"
      disabled={busy}
      onClick={async () => {
        setBusy(true);
        try {
          await exportSvgAsPng(target.current, `${name}.png`);
          toast.success('PNG сохранён', name);
        } catch (error) {
          toast.error('Не удалось сохранить PNG', error instanceof Error ? error.message : String(error));
        } finally {
          setBusy(false);
        }
      }}
    >
      <Icon name="download" size={13} />
      PNG
    </button>
  );
}

export function AnalyticsPage(): JSX.Element {
  const [period, setPeriod] = useState<Period>('month');
  const [dateFrom, setDateFrom] = useState(`${new Date().getFullYear()}-01-01`);
  const [dateTo, setDateTo] = useState(toIsoDate(new Date()));
  const [workshopId, setWorkshopId] = useState('');

  const statusRef = useRef<HTMLDivElement>(null);
  const workshopRef = useRef<HTMLDivElement>(null);
  const trendRef = useRef<HTMLDivElement>(null);
  const downtimeRef = useRef<HTMLDivElement>(null);

  const workshopsQuery = useQuery({
    queryKey: ['references', 'workshops'],
    queryFn: () => references.workshops(),
    staleTime: 10 * 60_000,
  });

  const params = {
    dateFrom,
    dateTo,
    workshopId: workshopId ? Number(workshopId) : undefined,
    period,
  };

  const reportQuery = useQuery({
    queryKey: ['analytics', 'report', params],
    queryFn: () => analytics.report(params),
  });

  const downtimeQuery = useQuery({
    queryKey: ['analytics', 'downtime', params],
    queryFn: () => analytics.downtime(params),
  });

  const crewsQuery = useQuery({
    queryKey: ['analytics', 'crews', { dateFrom, dateTo }],
    queryFn: () => analytics.crews({ dateFrom, dateTo }),
  });

  const report = reportQuery.data;
  const downtime = downtimeQuery.data;

  const created = report?.trend.reduce((sum, point) => sum + point.created, 0) ?? 0;
  const completed = report?.trend.reduce((sum, point) => sum + point.completed, 0) ?? 0;
  const totalDowntime = downtime?.timeline.reduce((sum, point) => sum + point.downtimeHours, 0) ?? 0;
  const emergencies = report?.ordersByType.find((slice) => slice.label === 'Аварийная')?.value ?? 0;
  const emergencyShare = created > 0 ? (emergencies / created) * 100 : 0;

  const crewColumns = useMemo<ColumnDef<CrewEfficiency, unknown>[]>(
    () => [
      {
        id: 'name',
        accessorKey: 'name',
        header: 'Бригада',
        size: 180,
        cell: ({ row }) => (
          <span className={styles.crewCell}>
            <span className={styles.crewName}>{row.original.name}</span>
            <span className={styles.crewCode}>{row.original.code}</span>
          </span>
        ),
      },
      {
        id: 'assigned',
        accessorKey: 'assigned',
        header: 'Назначено',
        size: 100,
        cell: ({ row }) => <span className={styles.num}>{formatNumber(row.original.assigned)}</span>,
      },
      {
        id: 'completed',
        accessorKey: 'completed',
        header: 'Выполнено',
        size: 100,
        cell: ({ row }) => <span className={styles.num}>{formatNumber(row.original.completed)}</span>,
      },
      {
        id: 'inTime',
        accessorKey: 'inTime',
        header: 'В срок',
        size: 90,
        meta: { className: styles.colTablet },
        cell: ({ row }) => <span className={styles.num}>{formatNumber(row.original.inTime)}</span>,
      },
      {
        id: 'averageCompletionHours',
        accessorKey: 'averageCompletionHours',
        header: 'Ср. время',
        size: 100,
        meta: { className: styles.colTablet },
        cell: ({ row }) => <span className={styles.num}>{formatHours(row.original.averageCompletionHours)}</span>,
      },
      {
        id: 'totalDowntimeHours',
        accessorKey: 'totalDowntimeHours',
        header: 'Простой',
        size: 100,
        cell: ({ row }) => <span className={styles.num}>{formatHours(row.original.totalDowntimeHours, 0)}</span>,
      },
      {
        id: 'totalMaterialCost',
        accessorKey: 'totalMaterialCost',
        header: 'Материалы',
        size: 120,
        meta: { className: styles.colTablet },
        cell: ({ row }) => <span className={styles.num}>{formatMoney(row.original.totalMaterialCost)}</span>,
      },
      {
        id: 'rating',
        accessorKey: 'rating',
        header: 'Рейтинг',
        size: 100,
        cell: ({ row }) => (
          <span className={styles.rating} title="Рейтинг 0–5">
            <Icon name="zap" size={13} />
            {row.original.rating.toFixed(1)}
          </span>
        ),
      },
    ],
    [],
  );

  const exportSummaryCsv = () => {
    if (!report) return;
    exportCsv(
      `аналитика-${dateFrom}-${dateTo}.csv`,
      [
        { key: 'metric', title: 'Показатель', value: (row: { metric: string; value: string }) => row.metric },
        { key: 'value', title: 'Значение', value: (row: { metric: string; value: string }) => row.value },
      ],
      [
        { metric: 'Период с', value: dateFrom },
        { metric: 'Период по', value: dateTo },
        { metric: 'Создано заявок', value: String(created) },
        { metric: 'Выполнено заявок', value: String(completed) },
        { metric: 'Доля аварийных, %', value: emergencyShare.toFixed(1) },
        { metric: 'Простои, ч', value: totalDowntime.toFixed(1) },
        ...report.equipmentByStatus.map((slice) => ({
          metric: `Оборудование — ${slice.label}`,
          value: String(slice.value),
        })),
        ...report.ordersByWorkshop.map((slice) => ({
          metric: `Заявки — ${slice.label}`,
          value: String(slice.value),
        })),
      ],
    );
    toast.success('Аналитика выгружена', 'CSV сформирован на клиенте');
  };

  return (
    <div className="page">
      <header className="page-head">
        <div className="page-head__title">
          <h1>Аналитика</h1>
          <p className="page-head__hint">
            {formatDate(dateFrom)} — {formatDate(dateTo)} · простои, выполнение ТО, эффективность бригад
          </p>
        </div>
        <div className="page-head__actions">
          <button type="button" className="btn" onClick={exportSummaryCsv} disabled={!report}>
            <Icon name="download" size={15} />
            Экспорт CSV
          </button>
        </div>
      </header>

      <Card flush>
        <div className={styles.filters}>
          <label className={styles.filterField}>
            <span className={styles.filterLabel}>Гранулярность</span>
            <select
              className="select select--inline"
              value={period}
              onChange={(event) => setPeriod(event.target.value as Period)}
            >
              <option value="day">По дням</option>
              <option value="week">По неделям</option>
              <option value="month">По месяцам</option>
            </select>
          </label>
          <label className={styles.filterField}>
            <span className={styles.filterLabel}>С</span>
            <input
              type="date"
              className="input input--inline"
              value={dateFrom}
              max={dateTo}
              onChange={(event) => setDateFrom(event.target.value)}
            />
          </label>
          <label className={styles.filterField}>
            <span className={styles.filterLabel}>По</span>
            <input
              type="date"
              className="input input--inline"
              value={dateTo}
              min={dateFrom}
              onChange={(event) => setDateTo(event.target.value)}
            />
          </label>
          <label className={styles.filterField}>
            <span className={styles.filterLabel}>Цех</span>
            <select
              className="select select--inline"
              value={workshopId}
              onChange={(event) => setWorkshopId(event.target.value)}
            >
              <option value="">Все цеха</option>
              {(workshopsQuery.data ?? []).map((workshop) => (
                <option key={workshop.id} value={workshop.id}>
                  {workshop.name}
                </option>
              ))}
            </select>
          </label>
        </div>
      </Card>

      <section className={styles.stats} aria-label="Сводка за период">
        <div className={styles.stat}>
          <span className={styles.statLabel}>Создано заявок</span>
          <span className={styles.statValue}>{formatNumber(created)}</span>
          <span className={styles.statHint}>за период</span>
        </div>
        <div className={styles.stat}>
          <span className={styles.statLabel}>Выполнено</span>
          <span className={styles.statValue}>{formatNumber(completed)}</span>
          <span className={styles.statHint}>
            {created > 0 ? formatPercent((completed / created) * 100, 0) : '—'} от созданных
          </span>
        </div>
        <div className={styles.stat}>
          <span className={styles.statLabel}>Аварийные заявки</span>
          <span className={styles.statValue}>{formatNumber(emergencies)}</span>
          <span className={styles.statHint}>{formatPercent(emergencyShare, 1)} от всех</span>
        </div>
        <div className={styles.stat}>
          <span className={styles.statLabel}>Суммарный простой</span>
          <span className={styles.statValue}>{formatHours(totalDowntime, 0)}</span>
          <span className={styles.statHint}>
            {formatCount(downtime?.topEquipment.length ?? 0, ['единица', 'единицы', 'единиц'])} в топе
          </span>
        </div>
      </section>

      <div className="grid-12">
        <div className="col-4" ref={statusRef}>
          <PieCard
            title="Оборудование по статусам"
            subtitle="текущее состояние парка"
            data={report?.equipmentByStatus ?? []}
            loading={reportQuery.isLoading}
            error={reportQuery.error}
            onRetry={() => reportQuery.refetch()}
            formatValue={(value) => `${formatNumber(value)} ед.`}
            actions={<PngButton target={statusRef} name="оборудование-по-статусам" />}
          />
        </div>

        <div className="col-4" ref={workshopRef}>
          <BarCard
            title="Заявки по цехам"
            subtitle="количество за период"
            data={(report?.ordersByWorkshop ?? []).map((slice) => ({
              id: slice.id,
              label: slice.label,
              value: slice.value,
            }))}
            orientation="horizontal"
            valueName="Заявки"
            formatValue={(value) => `${formatNumber(value)} шт.`}
            categoryWidth={150}
            loading={reportQuery.isLoading}
            error={reportQuery.error}
            onRetry={() => reportQuery.refetch()}
            actions={<PngButton target={workshopRef} name="заявки-по-цехам" />}
          />
        </div>

        <div className="col-4">
          <BarCard
            title="Заявки по типам"
            subtitle="плановая / аварийная / текущая"
            data={(report?.ordersByType ?? []).map((slice) => ({
              label: slice.label,
              value: slice.value,
              color:
                slice.label === 'Аварийная'
                  ? '#b91c1c'
                  : slice.label === 'Плановая'
                    ? '#2563eb'
                    : '#0e7490',
            }))}
            valueName="Заявки"
            formatValue={(value) => `${formatNumber(value)} шт.`}
            loading={reportQuery.isLoading}
            error={reportQuery.error}
            onRetry={() => reportQuery.refetch()}
          />
        </div>
      </div>

      <div className="grid-12">
        <div className="col-7" ref={trendRef}>
          <LineCard
            title="Динамика заявок"
            subtitle={`создано и выполнено · ${period === 'day' ? 'по дням' : period === 'week' ? 'по неделям' : 'по месяцам'}`}
            data={report?.trend ?? []}
            loading={reportQuery.isLoading}
            error={reportQuery.error}
            onRetry={() => reportQuery.refetch()}
            height={260}
            actions={<PngButton target={trendRef} name="динамика-заявок" />}
          />
        </div>

        <div className="col-5" ref={downtimeRef}>
          <BarCard
            title="Динамика простоев"
            subtitle="часы простоя по интервалам"
            data={(downtime?.timeline ?? []).map((point) => ({
              label: formatShortDate(point.period),
              value: point.downtimeHours,
            }))}
            valueName="Простой, ч"
            formatValue={(value) => formatHours(value, 0)}
            loading={downtimeQuery.isLoading}
            error={downtimeQuery.error}
            onRetry={() => downtimeQuery.refetch()}
            height={260}
            emptyText="Простоев за период нет"
            actions={<PngButton target={downtimeRef} name="динамика-простоев" />}
          />
        </div>
      </div>

      <div className="grid-12">
        <div className="col-5">
          <BarCard
            title="Топ-5 оборудования по простоям"
            subtitle="вклад в суммарный простой"
            data={(downtime?.topEquipment ?? []).map((item) => ({
              id: item.equipmentId,
              label: item.inventoryNumber,
              value: item.totalDowntimeHours,
              meta: item.name,
            }))}
            orientation="horizontal"
            valueName="Простой, ч"
            formatValue={(value) => formatHours(value, 0)}
            loading={downtimeQuery.isLoading}
            error={downtimeQuery.error}
            onRetry={() => downtimeQuery.refetch()}
            height={280}
            emptyText="За период простоев не было"
          />
        </div>

        <div className="col-7">
          <Card
            title="Эффективность бригад"
            subtitle="назначения, выполнение в срок, рейтинг"
            flush
          >
            <DataTable<CrewEfficiency>
              data={crewsQuery.data?.crews ?? []}
              columns={crewColumns}
              loading={crewsQuery.isLoading}
              fetching={crewsQuery.isFetching}
              error={crewsQuery.error}
              onRetry={() => crewsQuery.refetch()}
              dense
              emptyTitle="Нет данных по бригадам"
              emptyDescription="За выбранный период бригады не выполняли заявок."
            />
          </Card>
        </div>
      </div>
    </div>
  );
}
