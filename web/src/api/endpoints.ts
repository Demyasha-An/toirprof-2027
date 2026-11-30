/**
 * Типизированные вызовы REST API ТОиР-Проф.
 * Один модуль = одна точка правды о путях и параметрах (см. api/CONTRACT.md).
 */

import { http, resolveApiUrl, ApiError } from './client';
import { downloadBlob } from '@/lib/export';
import { fetchAllPages, type PageProgress } from '@/lib/pagination';
import type {
  AnalyticsReport,
  Crew,
  CrewRatingReport,
  DashboardSummary,
  DowntimeReport,
  EquipmentDetail,
  EquipmentShort,
  HealthStatus,
  MaintenanceType,
  Material,
  Page,
  PageParams,
  QueryParams,
  ReportExportParams,
  ReportLink,
  ReportType,
  RoleItem,
  ScheduleEntry,
  SelectItem,
  TokenResponse,
  TrendPoint,
  UserItem,
  UserMe,
  WorkOrder,
  WorkOrderDetail,
  WorkOrderMaterial,
  Workshop,
} from './types';

/** Сужает объект параметров до QueryParams, отбрасывая пустые значения. */
function toQuery(params: object): QueryParams {
  const result: QueryParams = {};
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') continue;
    if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') {
      result[key] = value;
    }
  }
  return result;
}

// ---------------------------------------------------------------------------
// Служебные
// ---------------------------------------------------------------------------

export const service = {
  health: () => http.get<HealthStatus>('/api/health', { anonymous: true }),
};

// ---------------------------------------------------------------------------
// Аутентификация
// ---------------------------------------------------------------------------

export const auth = {
  login: (email: string, password: string) =>
    http.post<TokenResponse>(
      '/api/auth/login',
      { email, password },
      { anonymous: true, skipUnauthorizedHandler: true },
    ),
  me: () => http.get<UserMe>('/api/auth/me'),
};

// ---------------------------------------------------------------------------
// Оборудование
// ---------------------------------------------------------------------------

export interface EquipmentListParams extends PageParams {
  workshopId?: number | null;
  status?: string;
  search?: string;
  criticality?: number | null;
  includeRetired?: boolean;
}

export const equipment = {
  list: (params: EquipmentListParams = {}) =>
    http.get<Page<EquipmentShort>>('/api/equipment', { query: toQuery(params) }),
  get: (id: number) => http.get<EquipmentDetail>(`/api/equipment/${id}`),
  select: () => http.get<SelectItem[]>('/api/equipment/select'),
  status: (id: number, status: string, reason?: string) =>
    http.patch<EquipmentDetail>(`/api/equipment/${id}/status`, { status, reason }),
};

// ---------------------------------------------------------------------------
// Заявки
// ---------------------------------------------------------------------------

export type WorkOrderSortField = 'createdAt' | 'number' | 'priority' | 'status' | 'plannedStart';

export interface WorkOrderListParams extends PageParams {
  workshopId?: number | null;
  status?: string;
  priority?: string;
  orderType?: string;
  assignedCrewId?: number | null;
  equipmentId?: number | null;
  dateFrom?: string;
  dateTo?: string;
  search?: string;
  sort?: WorkOrderSortField;
  order?: 'asc' | 'desc';
}

export const workOrders = {
  list: (params: WorkOrderListParams = {}) =>
    http.get<Page<WorkOrder>>('/api/work-orders', { query: toQuery(params) }),
  get: (id: number) => http.get<WorkOrderDetail>(`/api/work-orders/${id}`),
  byNumber: (number: string) =>
    http.get<WorkOrderDetail>(`/api/work-orders/by-number/${encodeURIComponent(number)}`),
  materials: (id: number) =>
    http.get<WorkOrderMaterial[]>(`/api/work-orders/${id}/materials`),
  create: (payload: Record<string, unknown>) =>
    http.post<WorkOrderDetail>('/api/work-orders', payload),
  close: (id: number, comment?: string) =>
    http.post<WorkOrderDetail>(`/api/work-orders/${id}/close`, { comment }),
  start: (id: number) => http.post<WorkOrderDetail>(`/api/work-orders/${id}/start`),
  assignCrew: (id: number, crewId: number) =>
    http.post<WorkOrderDetail>(`/api/work-orders/${id}/crew`, { crewId }),
};

// ---------------------------------------------------------------------------
// График ТО
// ---------------------------------------------------------------------------

export interface ScheduleListParams extends PageParams {
  workshopId?: number | null;
  equipmentId?: number | null;
  maintenanceTypeId?: number | null;
  status?: string;
  dateFrom?: string;
  dateTo?: string;
}

export const schedule = {
  list: (params: ScheduleListParams = {}, options: { signal?: AbortSignal } = {}) =>
    http.get<Page<ScheduleEntry>>('/api/maintenance-schedule', {
      query: toQuery(params),
      signal: options.signal,
    }),
  /**
   * Полный набор по фильтрам: API отдаёт максимум 200 строк на страницу,
   * поэтому последовательно загружаем все страницы (без молчаливого обрезания).
   */
  listAll: (
    params: Omit<ScheduleListParams, 'page' | 'pageSize'> = {},
    options: {
      signal?: AbortSignal;
      onProgress?: (progress: PageProgress) => void;
      pageSize?: number;
      maxPages?: number;
    } = {},
  ) =>
    fetchAllPages<ScheduleEntry>(
      (page) =>
        schedule.list(
          { ...params, page, pageSize: options.pageSize ?? 200 },
          { signal: options.signal },
        ),
      {
        signal: options.signal,
        onProgress: options.onProgress,
        maxPages: options.maxPages,
        key: (item) => item.id,
      },
    ),
  get: (id: number) => http.get<ScheduleEntry>(`/api/maintenance-schedule/${id}`),
  overdue: (workshopId?: number | null) =>
    http.get<ScheduleEntry[]>('/api/maintenance-schedule/overdue', {
      query: toQuery({ workshopId }),
    }),
  upcoming: (days = 14, workshopId?: number | null) =>
    http.get<ScheduleEntry[]>('/api/maintenance-schedule/upcoming', {
      query: toQuery({ days, workshopId }),
    }),
  plan: (id: number) =>
    http.post<WorkOrderDetail>(`/api/maintenance-schedule/${id}/plan`),
  complete: (id: number, completedDate?: string, notes?: string) =>
    http.post<ScheduleEntry>(`/api/maintenance-schedule/${id}/complete`, {
      completedDate,
      notes,
    }),
};

// ---------------------------------------------------------------------------
// Дашборд и аналитика
// ---------------------------------------------------------------------------

export interface AnalyticsParams {
  dateFrom?: string;
  dateTo?: string;
  workshopId?: number | null;
  period?: 'day' | 'week' | 'month';
}

export const dashboard = {
  summary: (params: AnalyticsParams = {}) =>
    http.get<DashboardSummary>('/api/dashboard/summary', { query: toQuery(params) }),
};

export const analytics = {
  report: (params: AnalyticsParams = {}) =>
    http.get<AnalyticsReport>('/api/analytics', { query: toQuery(params) }),
  downtime: (params: AnalyticsParams = {}) =>
    http.get<DowntimeReport>('/api/analytics/downtime', { query: toQuery(params) }),
  crews: (params: AnalyticsParams = {}) =>
    http.get<CrewRatingReport>('/api/analytics/crews', { query: toQuery(params) }),
  /** Лёгкий клиентский расчёт тренда «создано/выполнено» из отчёта. */
  trend: async (params: AnalyticsParams = {}): Promise<TrendPoint[]> =>
    (await analytics.report(params)).trend,
};

// ---------------------------------------------------------------------------
// Справочники
// ---------------------------------------------------------------------------

export interface MaterialListParams extends PageParams {
  search?: string;
  includeInactive?: boolean;
  onlyShortage?: boolean;
}

export interface UserListParams extends PageParams {
  search?: string;
  role?: string;
  workshopId?: number | null;
  includeInactive?: boolean;
}

export interface CrewListParams extends PageParams {
  workshopId?: number | null;
  search?: string;
  includeInactive?: boolean;
}

export interface UserSelectParams {
  search?: string;
  role?: string;
}

export const references = {
  workshops: () => http.get<Workshop[]>('/api/workshops'),
  roles: () => http.get<RoleItem[]>('/api/roles'),
  maintenanceTypes: (includeInactive = false) =>
    http.get<MaintenanceType[]>('/api/maintenance-types', {
      query: { includeInactive },
    }),
  materials: (params: MaterialListParams = {}) =>
    http.get<Page<Material>>('/api/materials', { query: toQuery(params) }),
  materialShortages: () =>
    http.get<Array<Material & { deficit: number }>>('/api/materials/shortages'),
  crews: (params: CrewListParams = {}) =>
    http.get<Page<Crew>>('/api/crews', { query: toQuery(params) }),
  users: (params: UserListParams = {}) =>
    http.get<Page<UserItem>>('/api/users', { query: toQuery(params) }),
  /** Быстрый справочник пользователей (доступен любой авторизованной роли). */
  usersSelect: (params: UserSelectParams = {}) =>
    http.get<SelectItem[]>('/api/users/select', { query: toQuery(params) }),
  usersAll: async (params: Omit<UserListParams, 'page' | 'pageSize'> = {}) => {
    const first = await references.users({ ...params, page: 1, pageSize: 100 });
    return first.items;
  },
};

// ---------------------------------------------------------------------------
// Отчёты
// ---------------------------------------------------------------------------

export interface ReportExportPayload {
  reportType: string;
  params: ReportExportParams;
}

export const reports = {
  list: () => http.get<ReportType[]>('/api/reports'),
  export: (payload: ReportExportPayload) =>
    http.post<ReportLink>('/api/reports/export', payload),
  /** Скачивание по временной ссылке: ссылка самодостаточна, без заголовка. */
  download: async (link: ReportLink): Promise<void> => {
    const url = resolveApiUrl(`/api/reports/download/${link.token}`);
    const response = await fetch(url, { headers: { Accept: '*/*' } });
    if (!response.ok) {
      const text = await response.text();
      let payload: unknown = null;
      try {
        payload = JSON.parse(text) as unknown;
      } catch {
        payload = text;
      }
      const envelope = payload as { message?: string; error_code?: string } | null;
      throw new ApiError({
        status: response.status,
        code: envelope?.error_code ?? `HTTP_${response.status}`,
        message:
          envelope?.message ??
          (response.status === 410
            ? 'Срок действия ссылки истёк — сформируйте отчёт заново.'
            : 'Не удалось скачать отчёт.'),
        payload,
        request: { method: 'GET', path: `/api/reports/download/${link.token}` },
      });
    }
    const blob = await response.blob();
    downloadBlob(blob, link.fileName);
  },
};

export { toQuery };