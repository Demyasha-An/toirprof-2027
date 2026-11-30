# Архитектура ТОиР-Проф

## 1. Общая схема

```
┌─────────────────────┐        ┌─────────────────────┐
│ Desktop (PySide6)   │        │ Web (React, SPA)    │
│ нативный клиент     │        │ браузер             │
└──────────┬──────────┘        └──────────┬──────────┘
           │ REST + JWT                   │ REST + JWT + SSE
           └──────────────┬───────────────┘
                          ▼
             ┌──────────────────────────┐
             │ API (FastAPI, Uvicorn)   │
             │ /api/*                   │
             │ envelope, RBAC, отчёты   │
             └────────────┬─────────────┘
                          ▼
             ┌──────────────────────────┐
             │ PostgreSQL 17            │
             │ 14 таблиц + триггеры     │
             │ + функции + аудит        │
             └──────────────────────────┘
```

Ни один клиент не подключается к БД напрямую. Вся бизнес-логика — в БД и API. Клиенты выполняют только отображение, навигацию и ввод.

## 2. Слои API

```
api/app/
├── main.py            создание приложения, роутеры, middleware
├── core/
│   ├── config.py      настройки из env
│   ├── db.py          engine, session, зависимости
│   ├── security.py    JWT, bcrypt, текущий пользователь
│   ├── rbac.py        проверка ролей и цеха
│   ├── errors.py      исключения и envelope
│   └── events.py      SSE-брокер
├── models/            SQLAlchemy-модели (14 таблиц)
├── schemas/           Pydantic: вход/выход, валидация полей
├── api/v1/
│   ├── auth.py
│   ├── equipment.py
│   ├── maintenance.py
│   ├── work_orders.py
│   ├── materials.py
│   ├── crews.py
│   ├── users.py
│   ├── analytics.py
│   ├── reports.py
│   └── events.py
├── services/          транзакции, жизненный цикл, расчёты
└── reports/           PDF (ReportLab), XLSX (openpyxl)
```

**Правило:** роутер принимает запрос и вызывает сервис; сервис работает с моделями и БД; схема отвечает за формат. Никакой SQL в роутерах.

## 3. Аутентификация и RBAC

- `POST /api/auth/login` → `{ email, password }` → JWT (HS256, TTL 8 ч).
- `GET /api/auth/me` → профиль: ФИО, роль, цех, бригада.
- Заголовок: `Authorization: Bearer <token>`.
- Пароли: bcrypt, в БД — `password_hash`.
- Роли: `admin`, `manager`, `engineer`, `master`, `crew_member`.
- Области демонстрационных ролей приведены в [руководстве API](../api/README.md): администратор — полный доступ; руководитель — чтение и отчёты; инженер — справочники, заявки и аналитика; мастер — свой цех; член бригады — назначенные ему заявки.
- Проверки доступа реализованы в API и дополнительно ограничивают мастера цехом, а члена бригады — назначенной заявкой. Точные правила операций смотрите в `api/CONTRACT.md`.
- Ошибки: 401 — нет/просрочен токен, 403 — нет прав.

## 4. Формат ответа

Успех:

```json
{ "success": true, "data": { }, "message": "OK", "error_code": null }
```

Ошибка:

```json
{ "success": false, "data": null, "message": "Поле planned_start не может быть раньше created_at", "error_code": "VALIDATION_ERROR" }
```

Коды: 200, 201, 400, 401, 403, 404, 409, 410, 429, 500.

## 5. Жизненный цикл заявки

```
создана → назначена → в работе → выполнена → закрыта
                ↘ ожидает материалов ↗
        ↘ отменена (только до фактического начала)
```

Правила:

- номер `Z-YYYY-NNNN` генерируется триггером/счётчиком;
- аварийная заявка требует `failure_reason`;
- назначение бригады проверяет пересечение интервалов;
- завершение списывает материалы с проверкой остатка;
- закрытие пересчитывает простой;
- отмена запрещена после `actual_start`.

## 6. Реал-тайм (Web)

- API отдаёт `GET /api/dashboard/events` (SSE).
- События: `work_order.created`, `work_order.status_changed`, `equipment.status_changed`, `schedule.updated`, `material.low_stock`.
- Web подписывается, инвалидирует кэш TanStack Query, показывает toast.
- Переподключение: 1 → 2 → 5 → 10 → 30 с, индикатор статуса.

## 7. Отчёты и экспорт

- `POST /api/reports/export` → `{ reportType, params }` → `{ url, expiresAt }`.
- Файл живёт 15 секунд, после — 410 Gone.
- PDF: ReportLab (таблицы, графики — изображения).
- XLSX: openpyxl.
- Внутри БД отчёт по цеху — `generate_workshop_report(...)`.

## 8. Соглашения именования

| Слой | Стиль | Пример |
|---|---|---|
| Таблицы | snake_case, множественное число | `work_orders` |
| Поля | snake_case | `inventory_number` |
| JSON | camelCase | `inventoryNumber` |
| Python | snake_case | `get_work_order` |
| Компоненты React | PascalCase | `EquipmentCard` |
| Файлы | kebab-case / snake_case по слою | `work-orders.tsx`, `work_orders.py` |

## 9. Конфигурация

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://toirprof:toirprof@localhost:55433/toirprof` | подключение |
| `JWT_SECRET` | — (обязательна) | подпись токена |
| `JWT_TTL_MINUTES` | `480` | время жизни |
| `CORS_ORIGINS` | `http://localhost:5173` | Web dev |
| `REPORT_TTL_SECONDS` | `15` | жизнь ссылки |
| `LOG_LEVEL` | `INFO` | логи |

## 10. Развёртывание

Локальная демонстрация запускает PostgreSQL через `db/compose.yaml`; API и Web
запускаются отдельными процессами из IDE. В репозитории нет общего Compose для
API/Web и нет production-сборки Web в nginx. Desktop — отдельное PySide6
приложение, которое обращается к API по HTTP.

## 11. Тестирование

| Уровень | Инструмент | Что покрывает |
|---|---|---|
| Unit (Desktop) | pytest | 5 функций: расчёт простоя, валидация заявки, стоимость материалов |
| Unit (API) | pytest | сервисы, валидаторы, генерация номера |
| Интеграционные | pytest + httpx | auth, RBAC, CRUD, жизненный цикл, отчёты |
| Сквозные | pytest + requests | сценарии из критериев |
| Ручные | чек-листы | UI Desktop и Web |

Все unit-тесты — без БД, сети, файлов и реального времени.
