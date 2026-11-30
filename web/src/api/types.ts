/**
 * DTO REST API ТОиР-Проф (camelCase, см. api/CONTRACT.md §5 и живую схему
 * /api/openapi.json). Все поля, которые клиент читает, описаны здесь; `null`
 * в ответе отражён как `T | null`.
 */

/** Единый конверт ответа API (§2 контракта). */
export interface Envelope<T> {
  success: boolean;
  data: T | null;
  message: string | null;
  error_code: string | null;
}

/** Постраничная выдача (`Envelope<Page<T>>`). */
export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  pageSize: number;
  totalPages: number;
}

/** Ошибка валидации поля из `data.errors[]` (400 VALIDATION_ERROR). */
export interface FieldErrorItem {
  field: string;
  message: string;
}

/** Тело ошибки 400: `{field, errors[]}`. */
export interface ValidationErrorData {
  field?: string;
  errors?: FieldErrorItem[];
}

// ---------------------------------------------------------------------------
// Аутентификация и пользователи
// ---------------------------------------------------------------------------

export type RoleCode = 'admin' | 'manager' | 'engineer' | 'master' | 'crew_member';

export interface UserMe {
  id: number;
  email: string;
  phone: string | null;
  lastName: string;
  firstName: string;
  middleName: string | null;
  fullName: string;
  role: RoleCode | string;
  roleName: string;
  workshopId: number | null;
  workshopName: string | null;
  isActive: boolean;
  crews: string[];
}

export interface TokenResponse {
  accessToken: string;
  tokenType: string;
  expiresIn: number;
  user: UserMe;
}

export interface UserItem {
  id: number;
  email: string;
  phone: string;
  lastName: string;
  firstName: string;
  middleName: string | null;
  fullName: string;
  role: string;
  roleName: string;
  workshopId: number | null;
  workshopName: string | null;
  birthDate: string | null;
  isActive: boolean;
  crews: string[];
  registeredAt: string;
}

// ---------------------------------------------------------------------------
// Справочники
// ---------------------------------------------------------------------------

export interface Workshop {
  id: number;
  code: string;
  name: string;
}

export interface RoleItem {
  id: number;
  code: string;
  name: string;
  description: string | null;
}

export interface SelectItem {
  id: number;
  label: string;
  extra: string | null;
}

export interface MaintenanceType {
  id: number;
  code: string;
  name: string;
  description: string | null;
  intervalDays: number | null;
  intervalHours: number | null;
  plannedDurationHours: number;
  requiresShutdown: boolean;
  isActive: boolean;
  usageCount: number;
}

export interface Material {
  id: number;
  sku: string;
  name: string;
  unit: string;
  stock: number;
  minStock: number;
  location: string | null;
  price: number;
  supplier: string | null;
  isActive: boolean;
  isShortage: boolean;
  totalWrittenOff: number;
  createdAt: string;
  updatedAt: string;
}

export interface Crew {
  id: number;
  code: string;
  name: string;
  specialty: string | null;
  workshopId: number | null;
  workshopName: string | null;
  isActive: boolean;
  memberCount: number;
}

// ---------------------------------------------------------------------------
// Оборудование
// ---------------------------------------------------------------------------

export type EquipmentStatus =
  | 'В работе'
  | 'В ремонте'
  | 'В простое'
  | 'Выведено из эксплуатации';

export interface EquipmentShort {
  id: number;
  inventoryNumber: string;
  name: string;
  model: string | null;
  workshopId: number;
  workshopName: string | null;
  status: string;
  criticality: number;
  commissionDate: string;
}

export interface StatusHistoryItem {
  id: number;
  status: string;
  changedAt: string;
  changedBy: number | null;
  reason: string | null;
}

export interface WorkOrderShort {
  id: number;
  number: string;
  title: string;
  status: string;
  priority: string;
  orderType: string;
  plannedStart: string | null;
  plannedEnd: string | null;
  actualStart: string | null;
  actualEnd: string | null;
  createdAt: string;
}

export interface EquipmentDetail extends EquipmentShort {
  serialNumber: string | null;
  manufacturer: string | null;
  startDate: string;
  decommissionDate: string | null;
  warrantyUntil: string | null;
  passportUrl: string | null;
  notes: string | null;
  createdAt: string;
  updatedAt: string;
  isDecommissioned: boolean;
  statusHistory: StatusHistoryItem[];
  workOrders: WorkOrderShort[];
}

// ---------------------------------------------------------------------------
// Заявки
// ---------------------------------------------------------------------------

export interface WorkOrder {
  id: number;
  number: string;
  orderType: string;
  title: string;
  status: string;
  priority: string;
  equipmentId: number;
  equipmentName: string | null;
  inventoryNumber: string | null;
  workshopId: number | null;
  workshopName: string | null;
  crewId: number | null;
  crewName: string | null;
  maintenanceTypeId: number | null;
  maintenanceTypeName: string | null;
  plannedStart: string | null;
  plannedEnd: string | null;
  actualStart: string | null;
  actualEnd: string | null;
  downtimeHours: number | null;
  createdAt: string;
}

export interface WorkOrderMaterial {
  id: number;
  materialId: number;
  sku: string | null;
  materialName: string | null;
  unit: string | null;
  quantity: number;
  unitPrice: number;
  cost: number;
  createdAt: string;
}

export interface WorkOrderTimelineItem {
  id: number;
  operation: string;
  createdAt: string;
  userId: number | null;
  userName: string | null;
  fromStatus: string | null;
  toStatus: string | null;
  summary: string | null;
}

export interface WorkOrderDetail extends WorkOrder {
  equipmentModel: string | null;
  description: string | null;
  failureReason: string | null;
  completionReport: string | null;
  scheduleId: number | null;
  createdBy: number;
  createdByName: string | null;
  assignedTo: number | null;
  assignedToName: string | null;
  closedAt: string | null;
  updatedAt: string;
  materials: WorkOrderMaterial[];
  timeline: WorkOrderTimelineItem[];
  materialCost: number;
}

// ---------------------------------------------------------------------------
// График ТО
// ---------------------------------------------------------------------------

export type ScheduleStatus =
  | 'Запланировано'
  | 'Назначено'
  | 'Выполняется'
  | 'Выполнено'
  | 'Отменено'
  | 'Просрочено';

export interface ScheduleEntry {
  id: number;
  equipmentId: number;
  equipmentName: string | null;
  inventoryNumber: string | null;
  workshopId: number | null;
  workshopName: string | null;
  maintenanceTypeId: number;
  maintenanceTypeName: string | null;
  intervalDays: number | null;
  plannedDate: string;
  status: string;
  crewId: number | null;
  crewName: string | null;
  completedDate: string | null;
  workOrderId: number | null;
  workOrderNumber: string | null;
  notes: string | null;
  isOverdue: boolean;
  daysLeft: number | null;
  createdAt: string;
  updatedAt: string;
}

// ---------------------------------------------------------------------------
// Дашборд и аналитика
// ---------------------------------------------------------------------------

export interface NamedSlice {
  id: number | null;
  label: string;
  value: number;
  percent: number | null;
}

export interface ValueSlice {
  label: string;
  value: number;
  percent?: number | null;
}

export interface TrendPoint {
  period: string;
  created: number;
  completed: number;
}

export interface DashboardSummary {
  periodFrom: string;
  periodTo: string;
  totalEquipment: number;
  inRepair: number;
  inIdle: number;
  activeOrders: number;
  ordersToday: number;
  completedLast30d: number;
  averageCompletionHours: number;
  downtimeHours30d: number;
  maintenancePlanPercent: number;
  emergencyShare: number;
  totalMaterialCost: number;
  byStatus: NamedSlice[];
  byWorkshop: NamedSlice[];
  byPriority: NamedSlice[];
  byOrderType: NamedSlice[];
}

export interface AnalyticsReport {
  periodFrom: string;
  periodTo: string;
  granularity: string;
  equipmentByStatus: NamedSlice[];
  ordersByWorkshop: NamedSlice[];
  ordersByType: NamedSlice[];
  ordersByPriority: NamedSlice[];
  trend: TrendPoint[];
}

export interface DowntimePoint {
  period: string;
  downtimeHours: number;
  orders: number;
}

export interface EquipmentDowntimeSlice {
  equipmentId: number;
  inventoryNumber: string;
  name: string;
  workshopName: string | null;
  ordersCount: number;
  totalDowntimeHours: number;
  sharePercent: number;
}

export interface DowntimeReport {
  periodFrom: string;
  periodTo: string;
  granularity: string;
  timeline: DowntimePoint[];
  topEquipment: EquipmentDowntimeSlice[];
}

export interface CrewEfficiency {
  crewId: number;
  code: string;
  name: string;
  assigned: number;
  completed: number;
  inTime: number;
  averageCompletionHours: number;
  totalDowntimeHours: number;
  totalMaterialCost: number;
  rating: number;
}

export interface CrewRatingReport {
  periodFrom: string;
  periodTo: string;
  crews: CrewEfficiency[];
}

export interface HealthStatus {
  status: string;
  service: string;
  version: string;
  database: string;
}

// ---------------------------------------------------------------------------
// Отчёты (PDF/XLSX по временной ссылке)
// ---------------------------------------------------------------------------

export interface ReportParam {
  name: string;
  type: string;
  required: boolean;
  description: string | null;
}

export interface ReportType {
  code: string;
  title: string;
  description: string;
  format: 'pdf' | 'xlsx' | string;
  contentType: string;
  params: ReportParam[];
}

export interface ReportExportParams {
  dateFrom: string;
  dateTo: string;
  workshopId?: number | null;
}

export interface ReportLink {
  url: string;
  token: string;
  expiresAt: string;
  fileName: string;
  contentType: string;
  sizeBytes: number;
  ttlSeconds: number;
}

// ---------------------------------------------------------------------------
// Параметры запросов
// ---------------------------------------------------------------------------

export type QueryParams = Record<string, string | number | boolean | null | undefined>;

export interface PageParams {
  page?: number;
  pageSize?: number;
}
