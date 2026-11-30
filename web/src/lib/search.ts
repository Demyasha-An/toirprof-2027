/**
 * Поиск на клиенте и построение адресов перехода из глобального поиска.
 * Вынесено из компонентов, чтобы поведение покрывалось unit-тестами.
 */

/** Приводит запрос к единому виду: trim, схлопывание пробелов, нижний регистр, ё → е. */
export function normalizeSearchTerm(raw: string): string {
  return raw
    .trim()
    .replace(/\s+/g, ' ')
    .toLocaleLowerCase('ru-RU')
    .replace(/ё/g, 'е');
}

/** Есть ли запрос в одном из полей (регистронезависимо, с нормализацией ё/пробелов). */
export function matchesSearch(
  term: string,
  values: ReadonlyArray<string | number | null | undefined>,
): boolean {
  const needle = normalizeSearchTerm(term);
  if (!needle) return true;
  const haystack = normalizeSearchTerm(
    values
      .filter((value): value is string | number => value !== null && value !== undefined)
      .join(' '),
  );
  return haystack.includes(needle);
}

/** Фильтр массива по набору полей; пустой запрос возвращает исходный массив. */
export function filterBySearch<T>(
  items: readonly T[],
  term: string,
  pick: (item: T) => ReadonlyArray<string | number | null | undefined>,
): T[] {
  const needle = normalizeSearchTerm(term);
  if (!needle) return [...items];
  return items.filter((item) => matchesSearch(needle, pick(item)));
}

export type GlobalSearchTarget =
  | { kind: 'equipment'; id: number }
  | { kind: 'workOrder'; id: number }
  | { kind: 'master'; name: string };

/**
 * Адрес перехода на конкретную запись/результаты:
 *  - оборудование и заявка открываются по `?id=` (карточка сразу);
 *  - мастер — список пользователей, отфильтрованный по ФИО.
 */
export function searchTargetHref(target: GlobalSearchTarget): string {
  switch (target.kind) {
    case 'equipment':
      return `/equipment?id=${encodeURIComponent(String(target.id))}`;
    case 'workOrder':
      return `/work-orders?id=${encodeURIComponent(String(target.id))}`;
    case 'master':
      return `/users?search=${encodeURIComponent(target.name.trim())}&role=master`;
  }
}
