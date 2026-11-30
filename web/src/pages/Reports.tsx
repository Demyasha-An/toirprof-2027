import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import { ApiError } from '@/api/client';
import { references, reports } from '@/api/endpoints';
import type { ReportLink, ReportType } from '@/api/types';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import { EmptyState, ErrorState } from '@/components/ui/Feedback';
import { Icon } from '@/components/ui/Icon';
import { Skeleton } from '@/components/ui/Loading';
import { daysAgo, formatDate, formatNumber, toIsoDate } from '@/lib/format';
import { toast } from '@/store/ui';

import styles from './Reports.module.css';

const FORMAT_LABELS: Record<string, string> = { pdf: 'PDF', xlsx: 'XLSX' };

export function ReportsPage(): JSX.Element {
  const [dateFrom, setDateFrom] = useState(daysAgo(30));
  const [dateTo, setDateTo] = useState(toIsoDate(new Date()));
  const [workshopId, setWorkshopId] = useState('');
  const [busy, setBusy] = useState<string | null>(null);
  const [links, setLinks] = useState<Record<string, ReportLink>>({});

  const catalogQuery = useQuery({
    queryKey: ['reports', 'catalog'],
    queryFn: () => reports.list(),
    staleTime: 10 * 60_000,
  });

  const workshopsQuery = useQuery({
    queryKey: ['references', 'workshops'],
    queryFn: () => references.workshops(),
    staleTime: 10 * 60_000,
  });

  const generate = async (type: ReportType) => {
    setBusy(type.code);
    try {
      const link = await reports.export({
        reportType: type.code,
        params: {
          dateFrom,
          dateTo,
          workshopId: workshopId ? Number(workshopId) : null,
        },
      });
      setLinks((prev) => ({ ...prev, [type.code]: link }));
      await reports.download(link);
      toast.success(
        'Отчёт сформирован',
        `${link.fileName} · ссылка действует ${link.ttlSeconds} с`,
      );
    } catch (error) {
      const description =
        error instanceof ApiError
          ? error.message
          : error instanceof Error
            ? error.message
            : 'Не удалось сформировать отчёт';
      toast.error('Ошибка формирования отчёта', description);
    } finally {
      setBusy(null);
    }
  };

  const reDownload = async (type: ReportType) => {
    const link = links[type.code];
    if (!link) return;
    setBusy(`again-${type.code}`);
    try {
      await reports.download(link);
      toast.success('Файл скачан', link.fileName);
    } catch (error) {
      const description = error instanceof Error ? error.message : String(error);
      toast.error('Ссылка недоступна', description);
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="page">
      <header className="page-head">
        <div className="page-head__title">
          <h1>Отчёты</h1>
          <p className="page-head__hint">
            Печатные формы формируются на сервере (PDF/XLSX) и отдаются по временной ссылке{' '}
            {Object.values(links)[0]?.ttlSeconds ?? 15} с.
          </p>
        </div>
      </header>

      <Card>
        <div className={styles.controls}>
          <label className={styles.control}>
            <span className={styles.controlLabel}>Период с</span>
            <input
              type="date"
              className="input input--inline"
              value={dateFrom}
              max={dateTo}
              onChange={(event) => setDateFrom(event.target.value)}
            />
          </label>
          <label className={styles.control}>
            <span className={styles.controlLabel}>по</span>
            <input
              type="date"
              className="input input--inline"
              value={dateTo}
              min={dateFrom}
              onChange={(event) => setDateTo(event.target.value)}
            />
          </label>
          <label className={styles.control}>
            <span className={styles.controlLabel}>Цех</span>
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
          <span className={styles.periodHint}>
            <Icon name="calendar" size={14} />
            {formatDate(dateFrom)} — {formatDate(dateTo)}
          </span>
        </div>
      </Card>

      {catalogQuery.error ? (
        <ErrorState error={catalogQuery.error} onRetry={() => catalogQuery.refetch()} />
      ) : catalogQuery.isLoading ? (
        <div className={styles.grid}>
          {Array.from({ length: 4 }, (_, index) => (
            <Card key={index} className={styles.card}>
              <Skeleton height={16} width="55%" />
              <Skeleton height={12} width="90%" />
              <Skeleton height={12} width="70%" />
              <Skeleton height={32} width={130} />
            </Card>
          ))}
        </div>
      ) : (catalogQuery.data?.length ?? 0) === 0 ? (
        <EmptyState
          title="Каталог отчётов пуст"
          description="Сервер не вернул ни одного типа отчёта."
          icon="reports"
        />
      ) : (
        <section className={styles.grid} aria-label="Доступные отчёты">
          {(catalogQuery.data ?? []).map((type) => {
            const link = links[type.code];
            const isBusy = busy === type.code;
            return (
              <Card key={type.code} className={styles.card}>
                <div className={styles.cardTop}>
                  <span className={styles.icon} aria-hidden="true">
                    <Icon name={type.format === 'pdf' ? 'reports' : 'file'} size={18} />
                  </span>
                  <h2 className={styles.cardTitle}>{type.title}</h2>
                  <Badge tone={type.format === 'pdf' ? 'danger' : 'success'} plain>
                    {FORMAT_LABELS[type.format] ?? type.format.toUpperCase()}
                  </Badge>
                </div>

                <p className={styles.cardText}>{type.description}</p>

                {type.params.length > 0 && (
                  <div className={styles.params}>
                    {type.params.map((param) => (
                      <span key={param.name} className={styles.param} title={param.description ?? undefined}>
                        {param.name}
                        {param.required ? ' *' : ''}
                      </span>
                    ))}
                  </div>
                )}

                <div className={styles.cardFooter}>
                  <span className={styles.format}>
                    {link ? (
                      <span className={styles.linkInfo} title={link.fileName}>
                        <Icon name="check" size={13} />
                        {link.fileName} · {formatNumber(link.sizeBytes / 1024, 1)} КБ
                      </span>
                    ) : (
                      'Сформировать и скачать'
                    )}
                  </span>
                  <div className={styles.buttons}>
                    {link && (
                      <button
                        type="button"
                        className="btn btn--sm"
                        onClick={() => reDownload(type)}
                        disabled={busy !== null}
                        title={`Повторно скачать файл по временной ссылке (живёт ${link.ttlSeconds} с)`}
                      >
                        {busy === `again-${type.code}` ? (
                          <span className="btn__spinner" aria-hidden="true" />
                        ) : (
                          <Icon name="download" size={14} />
                        )}
                        Скачать снова
                      </button>
                    )}
                    <button
                      type="button"
                      className="btn btn--primary btn--sm"
                      onClick={() => generate(type)}
                      disabled={busy !== null}
                    >
                      {isBusy ? (
                        <span className="btn__spinner" aria-hidden="true" />
                      ) : (
                        <Icon name="plus" size={14} />
                      )}
                      {isBusy ? 'Формируем…' : 'Сформировать'}
                    </button>
                  </div>
                </div>
              </Card>
            );
          })}
        </section>
      )}

      <p className={styles.note}>
        <Icon name="info" size={14} />
        Отчёт генерируется по запросу POST /api/reports/export и доступен по одноразовой ссылке
        GET /api/reports/download/&#123;token&#125;. Если ссылка истекла (410 Gone) — сформируйте
        отчёт повторно; интерфейс покажет понятное сообщение.
      </p>
    </div>
  );
}
