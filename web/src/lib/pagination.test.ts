import { describe, expect, it, vi } from 'vitest';

import {
  fetchAllPages,
  PaginationAbortError,
  type PageLike,
} from '@/lib/pagination';

interface Row {
  id: number;
}

function makePage(rows: Row[], page: number, total: number, pageSize = 2): PageLike<Row> {
  return {
    items: rows,
    total,
    page,
    pageSize,
    totalPages: Math.max(1, Math.ceil(total / pageSize)),
  };
}

describe('fetchAllPages', () => {
  it('загружает все страницы API и отдаёт полный набор', async () => {
    const all = Array.from({ length: 5 }, (_, index) => ({ id: index + 1 }));
    const load = vi.fn(async (page: number) =>
      makePage(all.slice((page - 1) * 2, page * 2), page, all.length),
    );
    const progress = vi.fn();

    const result = await fetchAllPages(load, { key: (row) => row.id, onProgress: progress });

    expect(result.items.map((row) => row.id)).toEqual([1, 2, 3, 4, 5]);
    expect(result.total).toBe(5);
    expect(result.pages).toBe(3);
    expect(result.truncated).toBe(false);
    expect(load).toHaveBeenCalledTimes(3);
    expect(progress).toHaveBeenLastCalledWith({
      loaded: 5,
      total: 5,
      page: 3,
      totalPages: 3,
    });
  });

  it('убирает дубликаты, если offset-страницы «сдвинулись»', async () => {
    const pages: Record<number, PageLike<Row>> = {
      1: makePage([{ id: 1 }, { id: 2 }], 1, 6),
      2: makePage([{ id: 2 }, { id: 3 }], 2, 6),
      3: makePage([{ id: 4 }, { id: 5 }], 3, 6),
    };

    const result = await fetchAllPages(async (page) => pages[page], { key: (row) => row.id });

    expect(result.items.map((row) => row.id)).toEqual([1, 2, 3, 4, 5]);
    expect(result.truncated).toBe(false);
  });

  it('честно помечает набор как неполный при достижении maxPages', async () => {
    const load = async (page: number) =>
      makePage(
        [
          { id: page * 10 + 1 },
          { id: page * 10 + 2 },
        ],
        page,
        10,
      );

    const result = await fetchAllPages(load, { maxPages: 2, key: (row) => row.id });

    expect(result.pages).toBe(2);
    expect(result.items).toHaveLength(4);
    expect(result.total).toBe(10);
    expect(result.truncated).toBe(true);
  });

  it('прерывает загрузку по AbortSignal', async () => {
    const controller = new AbortController();
    controller.abort();

    await expect(
      fetchAllPages(async (page) => makePage([{ id: page }], page, 10), {
        signal: controller.signal,
      }),
    ).rejects.toBeInstanceOf(PaginationAbortError);
  });

  it('пробрасывает ошибку страницы, не выдавая частичный набор за полный', async () => {
    const load = vi.fn(async (page: number) => {
      if (page === 2) throw new Error('API 500');
      return makePage([{ id: 1 }, { id: 2 }], page, 6);
    });

    await expect(fetchAllPages(load, { key: (row) => row.id })).rejects.toThrow('API 500');
    expect(load).toHaveBeenCalledTimes(2);
  });
});
