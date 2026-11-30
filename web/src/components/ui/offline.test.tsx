import { render, screen } from '@testing-library/react';
import type { ColumnDef } from '@tanstack/react-table';
import { afterEach, describe, expect, it } from 'vitest';

import { ApiError } from '@/api/client';
import { DataTable } from '@/components/ui/DataTable';
import { ErrorState } from '@/components/ui/Feedback';

function setOnline(value: boolean): void {
  Object.defineProperty(window.navigator, 'onLine', {
    configurable: true,
    get: () => value,
  });
}

function apiError(status: number): ApiError {
  return new ApiError({
    status,
    code: status === 0 ? 'NETWORK_ERROR' : `HTTP_${status}`,
    message: status === 0 ? 'Не удалось связаться с сервером.' : 'Ошибка API',
    request: { method: 'GET', path: '/api/test' },
  });
}

interface Row {
  name: string;
}

const columns: ColumnDef<Row, unknown>[] = [{ id: 'name', accessorKey: 'name', header: 'Название' }];

afterEach(() => setOnline(true));

describe('DataTable: offline и ошибки рефетча', () => {
  it('показывает явное офлайн-состояние вместо бесконечного скелетона', () => {
    setOnline(false);

    render(<DataTable<Row> data={[]} columns={columns} loading onRetry={() => undefined} />);

    expect(screen.getByText('Нет подключения к сети')).toBeTruthy();
    expect(screen.getByRole('button', { name: /Повторить/ })).toBeTruthy();
  });

  it('сохраняет уже загруженные строки при ошибке обновления и показывает Retry', () => {
    render(
      <DataTable<Row>
        data={[{ name: 'Станок 1' }]}
        columns={columns}
        error={apiError(500)}
        onRetry={() => undefined}
      />,
    );

    expect(screen.getByText('Станок 1')).toBeTruthy();
    expect(screen.getByText('Внутренняя ошибка API')).toBeTruthy();
    expect(screen.getByRole('button', { name: /Повторить/ })).toBeTruthy();
  });
});

describe('ErrorState: различение offline / upstream / 500', () => {
  it('503 — недоступный вышестоящий сервис', () => {
    render(<ErrorState error={apiError(503)} />);
    expect(screen.getByText('Сервис недоступен')).toBeTruthy();
  });

  it('500 — ответ самого API, а не сети', () => {
    render(<ErrorState error={apiError(500)} />);
    expect(screen.getByText('Внутренняя ошибка API')).toBeTruthy();
    expect(screen.getByText(/ответ самого API/)).toBeTruthy();
  });

  it('status 0 без сети — офлайн-сообщение', () => {
    setOnline(false);
    render(<ErrorState error={apiError(0)} />);
    expect(screen.getByText('Нет подключения к сети')).toBeTruthy();
  });

  it('status 0 при доступной сети — API не отвечает', () => {
    setOnline(true);
    render(<ErrorState error={apiError(0)} />);
    expect(screen.getByText('Сервер API недоступен')).toBeTruthy();
  });
});
