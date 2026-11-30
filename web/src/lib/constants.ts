/**
 * Константы предметной области: пункты меню, статусы, приоритеты, палитра.
 * Здесь же — тон бейджа для статуса, чтобы цветовая индикация была единой.
 */

export type IconName =
  | 'dashboard'
  | 'analytics'
  | 'orders'
  | 'equipment'
  | 'schedule'
  | 'references'
  | 'reports'
  | 'users'
  | 'logout'
  | 'search'
  | 'bell'
  | 'menu'
  | 'chevron-left'
  | 'chevron-right'
  | 'chevron-down'
  | 'close'
  | 'refresh'
  | 'alert'
  | 'check'
  | 'info'
  | 'download'
  | 'arrow-up'
  | 'arrow-down'
  | 'minus'
  | 'clock'
  | 'wrench'
  | 'plus'
  | 'lock'
  | 'filter'
  | 'trending'
  | 'calendar'
  | 'file'
  | 'shield'
  | 'activity'
  | 'zap'
  | 'eye'
  | 'eye-off';

export interface NavItem {
  to: string;
  label: string;
  icon: IconName;
  end?: boolean;
  hint: string;
}

export const NAV_ITEMS: NavItem[] = [
  { to: '/', label: 'Дашборд', icon: 'dashboard', end: true, hint: 'Сводка KPI и графики' },
  { to: '/analytics', label: 'Аналитика', icon: 'analytics', hint: 'Простои, бригады, тренды' },
  { to: '/work-orders', label: 'Заявки', icon: 'orders', hint: 'Жизненный цикл заявок' },
  { to: '/equipment', label: 'Оборудование', icon: 'equipment', hint: 'Парк и статусы' },
  { to: '/schedule', label: 'График ТО', icon: 'schedule', hint: 'Плановое обслуживание' },
  { to: '/references', label: 'Справочники', icon: 'references', hint: 'Виды ТО, материалы, бригады' },
  { to: '/reports', label: 'Отчёты', icon: 'reports', hint: 'Выгрузки и печатные формы' },
  { to: '/users', label: 'Пользователи', icon: 'users', hint: 'Учётные записи и роли' },
];

export const WORK_ORDER_STATUSES = [
  'Создана',
  'Назначена',
  'В работе',
  'Ожидает материалов',
  'Выполнена',
  'Закрыта',
  'Отменена',
] as const;

export const PRIORITIES = ['Низкий', 'Средний', 'Высокий', 'Критический'] as const;

export const ORDER_TYPES = ['Плановая', 'Аварийная', 'Текущая'] as const;

export const EQUIPMENT_STATUSES = [
  'В работе',
  'В ремонте',
  'В простое',
  'Выведено из эксплуатации',
] as const;

export const SCHEDULE_STATUSES = [
  'Запланировано',
  'Назначено',
  'Выполняется',
  'Выполнено',
  'Отменено',
  'Просрочено',
] as const;

export const PAGE_SIZES = [25, 50, 100] as const;

export type BadgeTone = 'neutral' | 'info' | 'success' | 'warning' | 'danger' | 'muted';

const STATUS_TONES: Record<string, BadgeTone> = {
  // Заявки
  Создана: 'neutral',
  Назначена: 'info',
  'В работе': 'info',
  'Ожидает материалов': 'warning',
  Выполнена: 'success',
  Закрыта: 'muted',
  Отменена: 'danger',
  // Оборудование
  'В ремонте': 'warning',
  'В простое': 'danger',
  'Выведено из эксплуатации': 'muted',
  // График ТО
  Запланировано: 'neutral',
  Назначено: 'info',
  Выполняется: 'warning',
  Выполнено: 'success',
  Просрочено: 'danger',
  // Приоритеты
  Низкий: 'muted',
  Средний: 'neutral',
  Высокий: 'warning',
  Критический: 'danger',
  // Типы заявок
  Плановая: 'info',
  Аварийная: 'danger',
  Текущая: 'neutral',
};

export function toneFor(value: string | null | undefined): BadgeTone {
  if (!value) return 'neutral';
  return STATUS_TONES[value] ?? 'neutral';
}

/** Палитра графиков: единая для всех диаграмм и легенд. */
export const CHART_COLORS = [
  '#2563eb',
  '#0e7490',
  '#f59e0b',
  '#15803d',
  '#b91c1c',
  '#7c3aed',
  '#0891b2',
  '#c2410c',
  '#4d7c0f',
  '#94a3b8',
] as const;

export const STATUS_COLORS: Record<string, string> = {
  'В работе': '#15803d',
  'В ремонте': '#f59e0b',
  'В простое': '#b91c1c',
  'Выведено из эксплуатации': '#94a3b8',
  'Создана': '#64748b',
  'Назначена': '#2563eb',
  'Запланировано': '#64748b',
  'Назначено': '#2563eb',
  'Выполняется': '#f59e0b',
  'Выполнено': '#15803d',
  'Просрочено': '#b91c1c',
  'Отменено': '#94a3b8',
};

export function colorFor(label: string, index = 0): string {
  return STATUS_COLORS[label] ?? CHART_COLORS[index % CHART_COLORS.length];
}

export const ROLE_LABELS: Record<string, string> = {
  admin: 'Администратор',
  manager: 'Руководитель',
  engineer: 'Инженер',
  master: 'Мастер',
  crew_member: 'Член бригады',
};

export function permissionHint(role: string | undefined): string {
  switch (role) {
    case 'admin':
      return 'Полный доступ, включая пользователей и справочники';
    case 'manager':
      return 'Просмотр всех данных, аналитика и отчёты';
    case 'engineer':
      return 'Оборудование, заявки, график ТО, материалы';
    case 'master':
      return 'Только свой цех: заявки, график, оборудование';
    case 'crew_member':
      return 'Просмотр заявок и графика своего цеха';
    default:
      return '';
  }
}

/** Сколько секунд живёт автообновление дашборда (критерий: 60 с). */
export const DASHBOARD_REFRESH_MS = 60_000;
