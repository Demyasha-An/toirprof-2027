import { describe, expect, it } from 'vitest';

import {
  filterBySearch,
  matchesSearch,
  normalizeSearchTerm,
  searchTargetHref,
} from '@/lib/search';

describe('normalizeSearchTerm', () => {
  it('схлопывает пробелы, приводит регистр и заменяет ё', () => {
    expect(normalizeSearchTerm('  ПОДШИПНИК   Ёмкость ')).toBe('подшипник емкость');
  });
});

describe('matchesSearch', () => {
  it('находит ФИО без учёта регистра и ё/е', () => {
    expect(matchesSearch('петров', ['Петров Пётр Петрович'])).toBe(true);
    expect(matchesSearch('пётр', ['Петров Петр Петрович'])).toBe(true);
    expect(matchesSearch('иванов', ['Петров Пётр'])).toBe(false);
  });

  it('пустой запрос пропускает любую запись', () => {
    expect(matchesSearch('   ', ['что угодно'])).toBe(true);
  });

  it('ищет по нескольким полям, включая числа', () => {
    expect(matchesSearch('инв-42', ['Станок', 'ИНВ-42', 42])).toBe(true);
  });
});

describe('filterBySearch', () => {
  const rows = [
    { id: 1, name: 'Насос', crew: 'Бригада №1' },
    { id: 2, name: 'Компрессор', crew: 'Бригада №2' },
  ];

  it('фильтрует по составному тексту', () => {
    expect(filterBySearch(rows, 'бригада №2', (row) => [row.name, row.crew]).map((row) => row.id)).toEqual([2]);
  });

  it('возвращает копию исходного массива при пустом запросе', () => {
    const result = filterBySearch(rows, '', (row) => [row.name]);
    expect(result).toEqual(rows);
    expect(result).not.toBe(rows);
  });
});

describe('searchTargetHref', () => {
  it('ведёт на конкретную карточку оборудования и заявки', () => {
    expect(searchTargetHref({ kind: 'equipment', id: 17 })).toBe('/equipment?id=17');
    expect(searchTargetHref({ kind: 'workOrder', id: 9 })).toBe('/work-orders?id=9');
  });

  it('кодирует ФИО мастера в параметре поиска', () => {
    expect(searchTargetHref({ kind: 'master', name: 'Петров Пётр' })).toBe(
      '/users?search=%D0%9F%D0%B5%D1%82%D1%80%D0%BE%D0%B2%20%D0%9F%D1%91%D1%82%D1%80&role=master',
    );
  });
});
