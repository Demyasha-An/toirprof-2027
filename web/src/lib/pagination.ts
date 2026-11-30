/**
 * Постраничная загрузка «всего набора» через REST API с ограничением на
 * количество страниц. Нужна там, где API отдаёт не больше 100–200 строк на
 * страницу, а интерфейс обязан работать с полным отфильтрованным набором
 * (график ТО, экспорт CSV).
 */

/** Минимальная форма страницы API (`Envelope<Page<T>>` после распаковки). */
export interface PageLike<T> {
  items: T[];
  total: number;
  page: number;
  pageSize: number;
  totalPages: number;
}

export interface PageProgress {
  /** Сколько уникальных строк уже собрано. */
  loaded: number;
  /** Сколько строк заявляет API (`total`). */
  total: number;
  /** Только что загруженная страница (1-based). */
  page: number;
  totalPages: number;
}

export interface FetchAllOptions<T> {
  /** Предохранитель от бесконечного цикла, если API вернёт противоречивые данные. */
  maxPages?: number;
  signal?: AbortSignal;
  onProgress?: (progress: PageProgress) => void;
  /** Ключ для дедупликации строк, которые могли сдвинуться между страницами. */
  key?: (item: T) => string | number;
}

export interface FetchAllResult<T> {
  items: T[];
  /** `total` из последнего ответа API. */
  total: number;
  /** Сколько страниц реально загружено. */
  pages: number;
  /** true, если остановились по maxPages, а API сообщает о ещё не загруженных страницах. */
  truncated: boolean;
}

/** Отмена загрузки набора (например, при смене фильтра или уходе со страницы). */
export class PaginationAbortError extends Error {
  override readonly name = 'PaginationAbortError';

  constructor() {
    super('Загрузка набора прервана');
  }
}

/**
 * Загружает все страницы, пока API не сообщит, что страницы кончились.
 *
 * Поведение:
 *  - `totalPages` берётся из ответа API, а не из предположений клиента;
 *  - дубликаты между страницами отбрасываются (offset-пагинация «плывёт»
 *    при параллельных изменениях данных);
 *  - при `maxPages` возвращается `truncated: true`, чтобы UI мог честно
 *    предупредить пользователя, а не молча обрезать набор;
 *  - ошибка любой страницы пробрасывается наверх — частичный набор не
 *    выдаётся за полный.
 */
export async function fetchAllPages<T>(
  load: (page: number) => Promise<PageLike<T>>,
  options: FetchAllOptions<T> = {},
): Promise<FetchAllResult<T>> {
  const maxPages = Math.max(1, options.maxPages ?? 500);
  const seen = options.key ? new Set<string | number>() : null;
  const items: T[] = [];
  let total = 0;
  let totalPages = 1;
  let page = 1;
  let pages = 0;
  let truncated = false;

  for (;;) {
    if (options.signal?.aborted) throw new PaginationAbortError();

    const result = await load(page);
    pages += 1;

    total = Number.isFinite(result.total) ? Math.max(0, result.total) : result.items.length;
    const pageSize = Math.max(1, result.pageSize || result.items.length || 1);
    totalPages = Math.max(
      1,
      Number.isFinite(result.totalPages) && result.totalPages > 0
        ? result.totalPages
        : Math.ceil(total / pageSize),
    );

    for (const item of result.items) {
      if (seen) {
        const key = options.key?.(item);
        if (key !== undefined && seen.has(key)) continue;
        if (key !== undefined) seen.add(key);
      }
      items.push(item);
    }

    options.onProgress?.({ loaded: items.length, total, page, totalPages });

    const lastPage = page >= totalPages || result.items.length === 0;
    if (lastPage) break;

    if (pages >= maxPages) {
      truncated = true;
      break;
    }

    page += 1;
  }

  return { items, total, pages, truncated };
}
