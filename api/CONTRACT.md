# ТОиР-Проф 2027 — контракт REST API

> Источник истины: живая схема `GET /api/openapi.json`, снятая с запущенного
> `app.main:app` (FastAPI / Pydantic 2) на момент **завершения Milestone 2**,
> и реальные проверки через запущенный API. Всё, что помечено
> **ПЛАНИРУЕТСЯ**, отсутствует в коде сейчас (Milestone 3).
>
> Обозначения статусов:
> - **готово** — эндпоинт реально отвечает на запущенном API (проверено и/или
>   покрыт тестом; на Milestone 2 зелёных тестов **103**).
> - **ПЛАНИРУЕТСЯ** — описан в референсе `reference/06-Референс/api/openapi.yaml`
>   и/или `PLAN.md`, но в коде отсутствует.

## Состояние на Milestone 2

- Реализовано: **46 путей**, **66 операций** (метод+путь).
- Папки роутеров: `app/api/v1/{auth,equipment,maintenance,references,schedule,work_orders,analytics}.py`.
- Тесты: `tests/` — 103 passed.
- Не реализовано (Milestone 3): отчёты PDF/XLSX с временной ссылкой, SSE
  `/api/dashboard/events`, rate limit → `429`, `POST /api/auth/register`,
  внешняя документация `docs/api/`.

Условные обозначения типов: `str`, `int`, `bool`, `float`/`number`,
`date` (`YYYY-MM-DD`), `datetime` (`ISO 8601`), `T | null` — nullable,
`T[]` — массив. `*` в моделях — обязательное поле.

---

## 0. Базовые сведения

| Параметр | Значение |
|---|---|
| Base URL (dev) | `http://127.0.0.1:8000` |
| Префикс API | `/api` (все бизнес-эндпоинты) |
| Формат | JSON (`application/json; charset=utf-8`), ключи в **camelCase** |
| Swagger UI | `/api/docs` |
| OpenAPI JSON | `/api/openapi.json` |
| Версия API | `0.1.0` (`APP_VERSION` в `app/main.py`) |
| CORS | `CORS_ORIGINS` по умолчанию `http://localhost:5173,http://127.0.0.1:5173`; `allow_credentials=true`, все методы, все заголовки |

> **Важно про `openapi.json`.** Официальные ответы FastAPI в файле помечены как
> `422 HTTPValidationError`, но **фактически** любая ошибка валидации запроса
> перехватывается обработчиком и отдаётся как **400 `VALIDATION_ERROR`** в
> конверте (см. §3). Схема `HTTPValidationError` в `openapi.json` — артефакт
> генерации; клиентам читать тело по §3, а не по 422.

---

## 1. Аутентификация

### Формат заголовка
```
Authorization: Bearer <accessToken>
```
- Все эндпоинты, кроме `POST /api/auth/login` и `GET /api/health`, требуют токен.
- Токен — JWT, алгоритм **HS256**, передаётся как есть после `Bearer `.
- Неверный/просроченный/отсутствующий токен → **401** (см. коды в §3).

### JWT payload (для справки; клиенту парсить не обязательно)
`{ sub: "<id>", email, role: "<code>", workshop_id: int|null, iat, exp }`
Выдаёт `create_access_token` (`app/core/security.py`).

### Время жизни
- `JWT_TTL_MINUTES` (по умолчанию **480 мин**) → в ответе `expiresIn` в **секундах**
  (`480 * 60 = 28800`). Проверено: `expiresIn = 28800`.
- Обновления токена (refresh) **нет**. Продление — только повторный `POST /api/auth/login`.

### Что делать при 401
1. Любой `401` (`UNAUTHORIZED` / `INVALID_TOKEN` / `TOKEN_EXPIRED` / `INVALID_CREDENTIALS`):
   токен не действует → **разлогинить**, очистить хранилище токена, показать экран входа.
2. Refresh-flow не реализован: повторять запрос бесполезно; нужен новый логин.
3. `403 USER_DISABLED` — учётка деактивирована; тоже на экран входа с сообщением.
4. Клиентам рекомендуется упреждающе логинить заново за 30–60 с до `expiresIn`,
   либо хранить `expiresAt = now + expiresIn`.

---

## 2. Envelope (единый конверт всех ответов)

Любой ответ API — объект:

```jsonc
{
  "success":  true,          // bool, всегда присутствует
  "data":     { ... } | [ ... ] | null,   // полезная нагрузка или null
  "message":  "OK" | null,   // человекочитаемое сообщение (рус.), может быть null
  "error_code": null         // null при успехе; строка при ошибке (см. §3)
}
```

- При успехе: `success=true`, `error_code=null`.
- При ошибке: `success=false`, `error_code` — код из §3, `data` обычно `null`
  (у `VALIDATION_ERROR` — объект с полями ошибки, у `CONFLICT` перехода
  статуса — объект с `fromStatus`/`toStatus`/`allowed`).
- Тип `Envelope<T>` в схеме (`schemas/common.py`), обёртка над любым DTO.

### `Page<T>` (постраничная выдача, лежит в `data`)
| Поле | Тип | Обяз. | Описание |
|---|---|---|:--:|
| `items` | `T[]` | * | элементы текущей страницы |
| `total` | `int` | * | всего записей |
| `page` | `int` | * | текущая страница (с 1) |
| `pageSize` | `int` | * | размер страницы |
| `totalPages` | `int` | * | вычисляется сервером: `ceil(total/pageSize)` |

### `SelectItem` (лёгкие списки `*/select`)
| Поле | Тип | Обяз. |
|---|---|:--:|
| `id` | `int` | * |
| `label` | `str` | * |
| `extra` | `str \| null` | |

---

## 3. Коды ошибок

Все ошибки — в том же конверте. Таблица `error_code`, которые реально
встречаются в `app/core/errors.py`, `rbac.py`, `security.py`, роутерах и триггерах БД:

| HTTP | `error_code` | Когда | `data` |
|---:|---|---|---|
| 400 | `VALIDATION_ERROR` | не пройдена валидация тела/query/path; бизнес-валидация: недопустимый `status`/`priority`/`orderType` в фильтре, аварийная заявка без `failureReason`, `quantity ≤ 0` в поступлении, несуществующий `crewId`/`role`/`workshopId`, `dateTo < dateFrom`, дата выполнения для «Выполнено» | `{field, errors:[{field,message}]}` |
| 401 | `UNAUTHORIZED` | нет токена / пользователь из токена не найден | `null` |
| 401 | `INVALID_CREDENTIALS` | неверный email/пароль при логине | `null` |
| 401 | `TOKEN_EXPIRED` | срок JWT истёк | `null` |
| 401 | `INVALID_TOKEN` | токен битый / нет `sub` / неверная подпись | `null` |
| 403 | `FORBIDDEN` | роль не та; мастер чужого цеха; у мастера нет цеха | `null` |
| 403 | `USER_DISABLED` | `is_active=false` | `null` |
| 404 | `NOT_FOUND` | объект по id не найден: оборудование, вид ТО, материал, бригада, пользователь, запись графика, заявка, заявка по номеру | `null` |
| 404 | `HTTP_404` | роут не найден (fallback Starlette) | `null` |
| 405 | `HTTP_405` | метод не поддерживается на пути | `null` |
| 409 | `CONFLICT` | UNIQUE/FK/CHECK БД; бизнес-конфликты (см. ниже) | `null` (у перехода статуса заявки — `{fromStatus,toStatus,allowed}`) |
| 500 | `INTERNAL_ERROR` | непредвиденная ошибка (без стектрейса клиенту) | `null` |

**409 `CONFLICT` реально возникает на:**
- дубль `inventoryNumber` / `code` вида ТО / `sku` материала / `code` бригады / `email`/`phone` пользователя;
- удаление с зависимостями: оборудование с заявками/графиком, вид ТО с графиком/заявками, материал с списаниями, бригада с заявками;
- деактивация вида ТО (`isActive=false`) при активном графике; деактивация бригады при назначенных заявках;
- дубль слота в графике (`uq_schedule_slot`), повторная `plan` из одной записи;
- удаление записи графика, из которой создана заявка; перепланирование выполненной записи;
- переход статуса заявки вне матрицы; отмена заявки после фактического начала; завершение/закрытие не из положенного статуса;
- недостаток материала на складе при списании (с указанием материала и остатка);
- пересечение интервалов бригады при назначении;
- деактивация собственной учётной записи;
- **`DELETE /api/users/{id}` — всегда 409** (физическое удаление запрещено).

> Fallback для любых `StarletteHTTPException`: `error_code = "HTTP_<status>"`
> (например `HTTP_404`, `HTTP_405`). Эндпоинтов с **`410`** и **`429`** сейчас
> нет — см. §6.

### Примеры тел (реальные ответы)

**400 VALIDATION_ERROR** (недостаёт полей при создании оборудования):
```json
{"success":false,"data":{"field":"inventoryNumber","errors":[{"field":"inventoryNumber","message":"обязательное поле"},{"field":"workshopId","message":"обязательное поле"}]},"message":"Поле 'inventoryNumber': обязательное поле","error_code":"VALIDATION_ERROR"}
```

**400 VALIDATION_ERROR** (аварийная заявка без причины):
```json
{"success":false,"data":null,"message":"Поле 'failureReason': для аварийной заявки обязательно указывается причина отказа","error_code":"VALIDATION_ERROR"}
```

**401 INVALID_CREDENTIALS** (логин):
```json
{"success":false,"data":null,"message":"Неверный email или пароль","error_code":"INVALID_CREDENTIALS"}
```

**403 FORBIDDEN** (мастер чужого цеха):
```json
{"success":false,"data":null,"message":"Доступ к оборудованию другого цеха запрещён","error_code":"FORBIDDEN"}
```

**409 CONFLICT** (недопустимый переход статуса заявки):
```json
{"success":false,"data":{"fromStatus":"Создана","toStatus":"Выполнена","allowed":["Назначена","Отменена"]},"message":"Переход «Создана» → «Выполнена» недопустим. Допустимые: Назначена, Отменена","error_code":"CONFLICT"}
```

**404 NOT_FOUND**:
```json
{"success":false,"data":null,"message":"Оборудование не найдено","error_code":"NOT_FOUND"}
```

**405 HTTP_405**:
```json
{"success":false,"data":null,"message":"Method Not Allowed","error_code":"HTTP_405"}
```

> Обработка 400 в клиентах: подсветить поля из `data.errors[].field` и показать
> `data.errors[].message`. `message` — общее сообщение (первая ошибка).

---

## 4. Таблица эндпоинтов (реально работающие)

Всего **66 операций** на **46 путях** (снято из живого `openapi.json`).

Легенда ролей: `—` = без токена; `any` = любой авторизованный (`READ_ROLES`);
`admin/engineer/master` = запись оборудования/заявок (`EQUIPMENT_WRITE_ROLES`,
`WORK_ORDER_WRITE_ROLES`); `admin/engineer` = справочники/материалы
(`REFERENCE_WRITE_ROLES`, `MATERIAL_WRITE_ROLES`); `admin` = бригады и
пользователи (`CREW_WRITE_ROLES`, `USER_ADMIN_ROLES`); `admin/master` =
закрытие заявки (`WORK_ORDER_CLOSE_ROLES`); `master@ws` = мастер ограничен своим цехом.

### 4.1 Система и аутентификация

| # | Метод | Путь | Назначение | Роль | Успех | Ошибки | Статус |
|--:|---|---|---|---|---|---|:--:|
| 1 | GET | `/api/health` | health-check + БД | — | 200 `Envelope<HealthStatus>` | — | готово |
| 2 | POST | `/api/auth/login` | вход, выдача JWT | — | 200 `Envelope<TokenResponse>` | 400, 401 `INVALID_CREDENTIALS`, 403 `USER_DISABLED` | готово |
| 3 | GET | `/api/auth/me` | профиль текущего | any | 200 `Envelope<UserMe>` | 401, 403 `USER_DISABLED` | готово |

### 4.2 Оборудование и виды ТО

| # | Метод | Путь | Назначение | Роль | Успех | Ошибки | Статус |
|--:|---|---|---|---|---|---|:--:|
| 4 | GET | `/api/equipment` | список + фильтры + пагинация | any; `master@ws` | 200 `Envelope<Page<EquipmentShort>>` | 400, 401, 403 | готово |
| 5 | GET | `/api/equipment/select` | краткий список `{id,label}` | any; `master@ws` | 200 `Envelope<SelectItem[]>` | 401, 403 | готово |
| 6 | GET | `/api/equipment/{id}` | карточка + история + заявки | any; `master@ws` | 200 `Envelope<EquipmentDetail>` | 401, 403, 404 | готово |
| 7 | POST | `/api/equipment` | создание оборудования | admin/engineer/master (`master@ws`) | **201** `Envelope<EquipmentDetail>` | 400, 401, 403, 409 | готово |
| 8 | PUT | `/api/equipment/{id}` | частичное обновление | admin/engineer/master (`master@ws`) | 200 `Envelope<EquipmentDetail>` | 400, 401, 403, 404, 409 | готово |
| 9 | DELETE | `/api/equipment/{id}` | удаление | admin/engineer/master (`master@ws`) | 200 `Envelope<null>` | 401, 403, 404, 409 | готово |
| 10 | PATCH | `/api/equipment/{id}/status` | смена статуса | admin/engineer/master (`master@ws`) | 200 `Envelope<EquipmentDetail>` | 400, 401, 403, 404, 409 | готово |
| 11 | GET | `/api/maintenance-types` | справочник видов ТО | any | 200 `Envelope<MaintenanceTypeOut[]>` | 401 | готово |
| 12 | POST | `/api/maintenance-types` | создание вида ТО | admin/engineer | **201** `Envelope<MaintenanceTypeOut>` | 400, 401, 403, 409 | готово |
| 13 | PUT | `/api/maintenance-types/{id}` | изменение | admin/engineer | 200 `Envelope<MaintenanceTypeOut>` | 400, 401, 403, 404, 409 | готово |
| 14 | DELETE | `/api/maintenance-types/{id}` | удаление | admin/engineer | 200 `Envelope<null>` | 401, 403, 404, 409 | готово |

### 4.3 Справочники: цеха, роли, материалы, бригады, пользователи

| # | Метод | Путь | Назначение | Роль | Успех | Ошибки | Статус |
|--:|---|---|---|---|---|---|:--:|
| 15 | GET | `/api/workshops` | справочник цехов | any | 200 `Envelope<WorkshopOut[]>` | 401 | готово |
| 16 | GET | `/api/roles` | справочник ролей | any | 200 `Envelope<RoleOut[]>` | 401 | готово |
| 17 | GET | `/api/materials` | материалы + фильтры + пагинация | any | 200 `Envelope<Page<MaterialOut>>` | 400, 401 | готово |
| 18 | GET | `/api/materials/select` | краткий список `{id,label}` | any | 200 `Envelope<SelectItem[]>` | 401 | готово |
| 19 | GET | `/api/materials/shortages` | дефицит (`stock ≤ minStock`) | any | 200 `Envelope<MaterialShortageOut[]>` | 401 | готово |
| 20 | GET | `/api/materials/{id}` | карточка материала | any | 200 `Envelope<MaterialOut>` | 401, 404 | готово |
| 21 | POST | `/api/materials` | создание материала | admin/engineer | **201** `Envelope<MaterialOut>` | 400, 401, 403, 409 | готово |
| 22 | PUT | `/api/materials/{id}` | изменение (не остаток) | admin/engineer | 200 `Envelope<MaterialOut>` | 400, 401, 403, 404 | готово |
| 23 | DELETE | `/api/materials/{id}` | удаление | admin/engineer | 200 `Envelope<null>` | 401, 403, 404, 409 | готово |
| 24 | POST | `/api/materials/{id}/receipt` | приход на склад | admin/engineer | 200 `Envelope<MaterialOut>` | 400 (`quantity≤0`), 401, 403, 404 | готово |
| 25 | GET | `/api/crews` | бригады + фильтры + пагинация | any; `master@ws` | 200 `Envelope<Page<CrewShortOut>>` | 400, 401, 403 | готово |
| 26 | GET | `/api/crews/select` | краткий список | any; `master@ws` | 200 `Envelope<SelectItem[]>` | 401, 403 | готово |
| 27 | GET | `/api/crews/{id}` | карточка бригады (состав, загрузка) | any; `master@ws` | 200 `Envelope<CrewDetail>` | 401, 403, 404 | готово |
| 28 | POST | `/api/crews` | создание бригады | admin | **201** `Envelope<CrewDetail>` | 400, 401, 403, 409 | готово |
| 29 | PUT | `/api/crews/{id}` | изменение / деактивация | admin | 200 `Envelope<CrewDetail>` | 400, 401, 403, 404, 409 | готово |
| 30 | DELETE | `/api/crews/{id}` | удаление | admin | 200 `Envelope<null>` | 401, 403, 404, 409 | готово |
| 31 | POST | `/api/crews/{id}/members` | добавить члена (`{userId}`) | admin | 200 `Envelope<CrewMemberOut[]>` | 400, 401, 403, 404, 409 | готово |
| 32 | POST | `/api/crews/{id}/members/{userId}` | добавить члена (в пути) | admin | 200 `Envelope<CrewMemberOut[]>` | 401, 403, 404, 409 | готово |
| 33 | DELETE | `/api/crews/{id}/members/{userId}` | убрать члена | admin | 200 `Envelope<CrewMemberOut[]>` | 401, 403, 404 | готово |
| 34 | GET | `/api/users` | пользователи + фильтры | admin | 200 `Envelope<Page<UserOut>>` | 400, 401, 403 | готово |
| 35 | GET | `/api/users/select` | краткий список | any | 200 `Envelope<SelectItem[]>` | 401 | готово |
| 36 | GET | `/api/users/{id}` | карточка | admin | 200 `Envelope<UserOut>` | 401, 403, 404 | готово |
| 37 | POST | `/api/users` | создание | admin | **201** `Envelope<UserOut>` | 400, 401, 403, 409 | готово |
| 38 | PUT | `/api/users/{id}` | изменение | admin | 200 `Envelope<UserOut>` | 400, 401, 403, 404, 409 | готово |
| 39 | PATCH | `/api/users/{id}/active` | деактивация/активация | admin | 200 `Envelope<UserOut>` | 400, 401, 403, 404, 409 | готово |
| 40 | DELETE | `/api/users/{id}` | **запрещено** (всегда 409) | admin | — | **409** `CONFLICT` | готово |

> `DELETE /api/users/{id}` в схеме объявлен с `status_code=409`: физическое
> удаление запрещено, использовать `PATCH /api/users/{id}/active`.

### 4.4 График ТО

| # | Метод | Путь | Назначение | Роль | Успех | Ошибки | Статус |
|--:|---|---|---|---|---|---|:--:|
| 41 | GET | `/api/maintenance-schedule` | список + фильтры + пагинация | any; `master@ws` | 200 `Envelope<Page<ScheduleOut>>` | 400, 401, 403 | готово |
| 42 | GET | `/api/maintenance-schedule/upcoming` | ближайшие N дней | any; `master@ws` | 200 `Envelope<ScheduleOut[]>` | 401, 403 | готово |
| 43 | GET | `/api/maintenance-schedule/overdue` | просроченные | any; `master@ws` | 200 `Envelope<ScheduleOut[]>` | 401, 403 | готово |
| 44 | GET | `/api/maintenance-schedule/{id}` | карточка записи | any; `master@ws` | 200 `Envelope<ScheduleOut>` | 401, 403, 404 | готово |
| 45 | POST | `/api/maintenance-schedule` | создание записи | admin/engineer/master (`master@ws`) | **201** `Envelope<ScheduleOut>` | 400, 401, 403, 409 (дубль слота) | готово |
| 46 | PUT | `/api/maintenance-schedule/{id}` | изменение | admin/engineer/master (`master@ws`) | 200 `Envelope<ScheduleOut>` | 400, 401, 403, 404, 409 (выполненная) | готово |
| 47 | DELETE | `/api/maintenance-schedule/{id}` | удаление | admin/engineer/master (`master@ws`) | 200 `Envelope<null>` | 401, 403, 404, 409 (создана заявка) | готово |
| 48 | PATCH | `/api/maintenance-schedule/{id}/status` | смена статуса | admin/engineer/master (`master@ws`) | 200 `Envelope<ScheduleOut>` | 400 («Выполнено» без `completedDate`), 401, 403, 404 | готово |
| 49 | POST | `/api/maintenance-schedule/{id}/plan` | создать заявку из записи | admin/engineer/master (`master@ws`) | **201** `Envelope<WorkOrderDetail>` | 401, 403, 404, 409 (повтор / «Выполнено»/«Отменено») | готово |

### 4.5 Заявки

| # | Метод | Путь | Назначение | Роль | Успех | Ошибки | Статус |
|--:|---|---|---|---|---|---|:--:|
| 50 | GET | `/api/work-orders` | список + фильтры + сортировка + пагинация | any; `master@ws` | 200 `Envelope<Page<WorkOrderListOut>>` | 400, 401, 403 | готово |
| 51 | GET | `/api/work-orders/select` | краткий список | any | 200 `Envelope<SelectItem[]>` | 401 | готово |
| 52 | GET | `/api/work-orders/by-number/{number}` | по номеру `Z-ГГГГ-NNNN` | any; `master@ws` | 200 `Envelope<WorkOrderDetail>` | 401, 403, 404 | готово |
| 53 | GET | `/api/work-orders/{id}` | карточка + материалы + таймлайн | any; `master@ws` | 200 `Envelope<WorkOrderDetail>` | 401, 403, 404 | готово |
| 54 | POST | `/api/work-orders` | создание (автономер) | admin/engineer/master (`master@ws`) | **201** `Envelope<WorkOrderDetail>` | 400 (аварийная без причины), 401, 403, 409 | готово |
| 55 | PUT | `/api/work-orders/{id}` | изменение (не терминальная) | admin/engineer/master (`master@ws`) | 200 `Envelope<WorkOrderDetail>` | 400, 401, 403, 404, 409 | готово |
| 56 | PATCH | `/api/work-orders/{id}/status` | переход по матрице | admin/engineer/master (`master@ws`) | 200 `Envelope<WorkOrderDetail>` | 400, 401, 403, 404, 409 (недопустимый переход) | готово |
| 57 | POST | `/api/work-orders/{id}/crew` | назначить бригаду | admin/engineer/master (`master@ws`) | 200 `Envelope<WorkOrderDetail>` | 400 (`crewId`), 401, 403, 404, 409 (пересечение/неактивна) | готово |
| 58 | POST | `/api/work-orders/{id}/start` | старт работ | admin/engineer/master (`master@ws`) | 200 `Envelope<WorkOrderDetail>` | 401, 403, 404, 409 | готово |
| 59 | POST | `/api/work-orders/{id}/complete` | завершение + списание | admin/engineer/master (`master@ws`) | 200 `Envelope<WorkOrderDetail>` | 400 (даты/материал), 401, 403, 404, 409 (недостаток) | готово |
| 60 | POST | `/api/work-orders/{id}/close` | закрытие | **admin/master** (`master@ws`) | 200 `Envelope<WorkOrderDetail>` | 401, 403, 404, 409 | готово |
| 61 | GET | `/api/work-orders/{id}/materials` | списания материалов | any; `master@ws` | 200 `Envelope<WorkOrderMaterialOut[]>` | 401, 403, 404 | готово |
| 62 | GET | `/api/work-orders/{id}/cost` | стоимость материалов | any; `master@ws` | 200 `Envelope<WorkOrderCost>` | 401, 403, 404 | готово |

### 4.6 Аналитика и дашборд

| # | Метод | Путь | Назначение | Роль | Успех | Ошибки | Статус |
|--:|---|---|---|---|---|---|:--:|
| 63 | GET | `/api/dashboard/summary` | KPI + срезы | any; `master@ws` | 200 `Envelope<DashboardSummary>` | 400 (даты), 401, 403 | готово |
| 64 | GET | `/api/analytics` | распределения + тренд | any; `master@ws` | 200 `Envelope<AnalyticsReport>` | 400 (даты/period), 401, 403 | готово |
| 65 | GET | `/api/analytics/downtime` | динамика простоев + топ-5 | any; `master@ws` | 200 `Envelope<DowntimeReport>` | 400, 401, 403 | готово |
| 66 | GET | `/api/analytics/crews` | рейтинг бригад | any | 200 `Envelope<CrewRatingReport>` | 400, 401, 403 | готово |

> Всего операций в таблицах §4.1–4.6 — **66** (нумерация сквозная 1–66,
> `GET /api/health` — №1).

### 4.7 Детали параметров запросов

**GET `/api/equipment`** (query, все необязательные):

| Параметр (alias) | Тип | Ограничения | По умолчанию | Примечание |
|---|---|---|---|---|
| `workshopId` | int | `> 0` | — | мастеру подменяется своим цехом; чужой → 403 |
| `status` | str | одно из 4 статусов | — | иное → 400 `VALIDATION_ERROR` |
| `search` | str | `maxLength 100` | — | ILIKE по `inventoryNumber` и `name` |
| `criticality` | int | `1..5` | — | |
| `includeRetired` | bool | — | `false` | `false` — скрывает «Выведено из эксплуатации» |
| `page` | int | `>= 1` | `1` | |
| `pageSize` | int | `1..100` | `25` | |

Сортировка списка оборудования фиксированная: по `inventoryNumber` (ASC).

**GET `/api/materials`**:

| Параметр | Тип | По умолчанию | Примечание |
|---|---|---|---|
| `search` | str (`maxLength 100`) | — | по `sku`/`name`/`supplier` |
| `includeInactive` | bool | `false` | иначе только активные |
| `onlyShortage` | bool | `false` | остаток `≤ minStock` |
| `page` | int `>= 1` | `1` | |
| `pageSize` | int `1..200` | `25` | |

**GET `/api/crews`**: `workshopId` (int `>0`), `search` (`maxLength 100`),
`includeInactive` (bool, `false`), `page`, `pageSize` (`1..200`, `25`).

**GET `/api/users`** (admin): `search` (`maxLength 100`), `role` (`maxLength 30`),
`workshopId` (int `>0`), `includeInactive` (bool, `false`), `page`, `pageSize` (`1..200`, `25`).

**GET `/api/maintenance-schedule`**:

| Параметр | Тип | Примечание |
|---|---|---|
| `workshopId` | int `>0` | мастеру подменяется / чужой → 403 |
| `equipmentId` | int `>0` | |
| `maintenanceTypeId` | int `>0` | |
| `status` | str | одно из 6 статусов, иное → 400 |
| `dateFrom`, `dateTo` | date | период плановой даты |
| `page`, `pageSize` | int | `ge=1`, `1..200`, `25` |

`GET .../upcoming`: `days` (int `1..365`, по умолчанию `7`), `workshopId`.
`GET .../overdue`: только `workshopId`.

**GET `/api/work-orders`**:

| Параметр | Тип | По умолчанию | Примечание |
|---|---|---|---|
| `workshopId` | int `>0` | — | мастер — свой цех |
| `status` | str | — | одно из 7 статусов, иное → 400 |
| `priority` | str | — | одно из 4, иное → 400 |
| `orderType` | str | — | одно из 3, иное → 400 |
| `assignedCrewId` | int `>0` | — | |
| `equipmentId` | int `>0` | — | |
| `dateFrom`, `dateTo` | date | — | период создания |
| `search` | str (`maxLength 100`) | — | номер/описание |
| `sort` | str | `createdAt` | допустимо: `createdAt`, `number`, `priority`, `status`, `plannedStart`; неизвестное → fallback `createdAt` |
| `order` | str | `desc` | `asc`\|`desc` (иное → 400) |
| `page` | int `>= 1` | `1` | |
| `pageSize` | int `1..200` | `25` | |

**Аналитика** (`/dashboard/summary`, `/analytics`, `/analytics/downtime`,
`/analytics/crews`): `dateFrom`, `dateTo` (по умолчанию последние 30 дней,
`dateTo < dateFrom` → 400), `workshopId`. Дополнительно у `/analytics` и
`/analytics/downtime` — `period` ∈ `day|week|month` (default `day` и `week`
соответственно; иное → 400).

---

## 5. Модели данных (DTO)

Получены из реального `openapi.json`. `*` — обязательное поле в ответе
(или в теле создания). Алиасы = имена в JSON.

### 5.1 `HealthStatus`
| Поле | Тип | Обяз. | Прим. |
|---|---|:--:|---|
| `status` | str | | default `"ok"` |
| `service` | str | * | `"toirprof-api"` |
| `version` | str | * | `"0.1.0"` |
| `database` | str | * | `"ok"` \| `"error"` |

### 5.2 `LoginRequest`
`email` (str, 3..120) *, `password` (str, 1..200) *.

### 5.3 `TokenResponse`
| Поле | Тип | Обяз. |
|---|---|:--:|
| `accessToken` | str | * |
| `tokenType` | str | (default `"bearer"`) |
| `expiresIn` | int | * |
| `user` | `UserMe` | * |

### 5.4 `UserMe` (профиль; `/auth/me` и `user` в `TokenResponse`)
| Поле | Тип | Обяз. |
|---|---|:--:|
| `id` | int | * |
| `email` | str | * |
| `phone` | str\|null | |
| `lastName`, `firstName` | str | * |
| `middleName` | str\|null | |
| `fullName` | str | * |
| `role` | str | * (`admin`\|`manager`\|`engineer`\|`master`\|`crew_member`) |
| `roleName` | str | * |
| `workshopId` | int\|null | |
| `workshopName` | str\|null | |
| `isActive` | bool | * |
| `crews` | str[] | |

> Роль «члена бригады» в БД/коде — **`crew_member`** (не `crew`, как в старых
> доках). Клиенты опираются на `crew_member`.

### 5.5 `UserOut` (элемент `/api/users`, карточка)
= `UserMe` + `registeredAt: datetime*`, `birthDate: date|null`; `phone` здесь
обязателен (`str*`).

### 5.6 `UserCreate` / `UserUpdate` / `UserActiveUpdate`
| Поле | Create | Update | Ограничения |
|---|---|---|---|
| `email` | * | opt | 3..120 |
| `phone` | * | opt | 10..20 |
| `lastName`, `firstName` | * | opt | 1..60 |
| `middleName` | opt | opt | |
| `password` | * | opt | Create 4..200; Update — если задан, перехешируется |
| `role` | * | opt | код роли, иначе 400 |
| `workshopId` | opt | opt | `>0`, иначе 400 |
| `birthDate` | opt | opt | date |
| `isActive` | opt | — | default `true` |

`UserActiveUpdate`: `isActive: bool*`, `reason: str|null`.

### 5.7 `WorkshopOut` / `RoleOut`
`WorkshopOut`: `id:int*`, `code:str*`, `name:str*`.
`RoleOut`: `id:int*`, `code:str*`, `name:str*`, `description:str|null`.

### 5.8 `MaterialOut` / `MaterialShortageOut`
`MaterialOut`:
| Поле | Тип | Обяз. |
|---|---|:--:|
| `id` | int | * |
| `sku` | str | * |
| `name` | str | * |
| `unit` | str | * |
| `stock` | number | * |
| `minStock` | number | * |
| `location` | str\|null | |
| `price` | number | * |
| `supplier` | str\|null | |
| `isActive` | bool | * |
| `isShortage` | bool | (default `false`) |
| `totalWrittenOff` | number | (default `0`) |
| `createdAt`, `updatedAt` | datetime | * |

`MaterialShortageOut`: `id*`, `sku*`, `name*`, `unit*`, `stock*`, `minStock*`,
`deficit*` (= `minStock - stock`), `location|null`.

`MaterialCreate`: `sku*` (1..30), `name*` (1..150), `unit*` (1..20), `stock`
(number, default 0), `minStock` (default 0), `location`, `price` (default 0),
`supplier`, `isActive` (default true). `MaterialUpdate` — все opt, **без `stock`**
(остаток меняется только через `/receipt`). `MaterialReceipt`: `quantity:number*`
(`>0`, иначе 400), `comment:str|null`.

### 5.9 `CrewShortOut` / `CrewDetail` / `CrewMemberOut`
`CrewShortOut`: `id*`, `code*`, `name*`, `specialty|null`, `workshopId|null`,
`workshopName|null`, `isActive*`, `memberCount` (default 0).
`CrewDetail` = `CrewShortOut` + `members: CrewMemberOut[]`, `activeOrders`,
`inProgressOrders`, `completedOrders`, `totalDowntimeHours`, `workloadPercent`,
`rating: number|null` (все с default).
`CrewMemberOut`: `userId*`, `fullName*`, `email*`, `role*`, `joinedAt:date*`.

`CrewCreate`: `code*` (1..20), `name*` (1..100), `specialty|null`, `workshopId|null`,
`isActive` (default true). `CrewUpdate` — все opt. `CrewMemberAdd`: `userId:int|null`
(в теле `POST /members` обязателен, иначе 400).

### 5.10 `EquipmentShort` / `EquipmentDetail`
`EquipmentShort`: `id*`, `inventoryNumber*`, `name*`, `model|null`, `workshopId*`,
`workshopName|null`, `status*`, `criticality*`, `commissionDate:date*`.
`EquipmentDetail` = `EquipmentShort` + `serialNumber|null`, `manufacturer|null`,
`startDate:date*`, `decommissionDate:date|null`, `warrantyUntil:date|null`,
`passportUrl|null`, `notes|null`, `createdAt*`, `updatedAt*`, `isDecommissioned*`,
`statusHistory: StatusHistoryItem[]`, `workOrders: WorkOrderShort[]`.

`status` ∈ `"В работе"` \| `"В ремонте"` \| `"В простое"` \| `"Выведено из эксплуатации"`.

`StatusHistoryItem`: `id*`, `status*`, `changedAt:datetime*`, `changedBy:int|null`,
`reason:str|null`.

`EquipmentCreate`: `inventoryNumber*` (1..30), `name*` (1..150), `model|null`,
`serialNumber|null`, `manufacturer|null`, `workshopId*` (`>0`), `commissionDate*`,
`startDate*`, `status` (default `"В работе"`), `criticality` (default 3, 1..5),
`warrantyUntil|null`, `passportUrl|null`, `notes|null`.
`EquipmentUpdate` — те же поля, все opt, **без `status`** (меняется `PATCH /status`).
`EquipmentStatusUpdate`: `status*` (enum 4), `reason|null`, `decommissionDate|null`.

### 5.11 `MaintenanceTypeOut` / Create / Update
`MaintenanceTypeOut`: `id*`, `code*`, `name*`, `description|null`,
`intervalDays:int|null`, `intervalHours:int|null`, `plannedDurationHours:number*`,
`requiresShutdown:bool*`, `isActive:bool*`, `usageCount:int` (default 0).
`MaintenanceTypeCreate`: `code*` (1..20, uniq), `name*` (1..120), `description`,
`intervalDays`, `intervalHours`, `plannedDurationHours` (default 0, `>=0`),
`requiresShutdown` (default true), `isActive` (default true).
`MaintenanceTypeUpdate` — все opt; `isActive=false` при активном графике → 409.

### 5.12 `ScheduleOut` / Create / Update / StatusUpdate
| Поле `ScheduleOut` | Тип | Обяз. |
|---|---|:--:|
| `id` | int | * |
| `equipmentId` | int | * |
| `equipmentName`, `inventoryNumber` | str\|null | |
| `workshopId` | int\|null | |
| `workshopName` | str\|null | |
| `maintenanceTypeId` | int | * |
| `maintenanceTypeName`, `intervalDays` | str\|null / int\|null | |
| `plannedDate` | date | * |
| `status` | str | * |
| `crewId` | int\|null | |
| `crewName` | str\|null | |
| `completedDate` | date\|null | |
| `workOrderId` | int\|null | |
| `workOrderNumber` | str\|null | |
| `notes` | str\|null | |
| `isOverdue` | bool | (default `false`) |
| `daysLeft` | int\|null | |
| `createdAt`, `updatedAt` | datetime | * |

Статусы: `Запланировано` \| `Назначено` \| `Выполняется` \| `Выполнено` \| `Отменено` \| `Просрочено`
(активные: `Запланировано, Назначено, Выполняется, Просрочено`).

`ScheduleCreate`: `equipmentId*`, `maintenanceTypeId*`, `plannedDate*`,
`status` (default `"Запланировано"`; `"Выполнено"` запрещён → 400), `crewId|null`,
`notes|null`. `ScheduleUpdate`: `equipmentId|null`, `maintenanceTypeId|null`,
`plannedDate|null`, `crewId|null`, `notes|null` (выполненную перепланировать нельзя → 409).
`ScheduleStatusUpdate`: `status*`, `completedDate:date|null` (для `"Выполнено"` обязателен → 400).

### 5.13 `WorkOrderListOut` / `WorkOrderDetail` / `WorkOrderShort`
`WorkOrderListOut` (элемент списка): `id*`, `number*`, `orderType*`, `title*`,
`status*`, `priority*`, `equipmentId*`, `equipmentName|null`, `inventoryNumber|null`,
`workshopId|null`, `workshopName|null`, `crewId|null`, `crewName|null`,
`maintenanceTypeId|null`, `maintenanceTypeName|null`, `plannedStart:date|null`,
`plannedEnd:date|null`, `actualStart:datetime|null`, `actualEnd:datetime|null`,
`downtimeHours:number|null`, `createdAt:datetime*`.

`WorkOrderDetail` = `WorkOrderListOut` + `equipmentModel|null`, `description|null`,
`failureReason|null`, `completionReport|null`, `scheduleId|null`, `createdBy:int*`,
`createdByName|null`, `assignedTo:int|null`, `assignedToName|null`, `closedAt|null`,
`updatedAt:datetime*`, `materials: WorkOrderMaterialOut[]`,
`timeline: WorkOrderTimelineItem[]`, `materialCost:number` (default 0).

`WorkOrderShort` (вложен в карточку оборудования): `id*`, `number*`, `title*`,
`status*`, `priority*`, `orderType*`, `plannedStart|null`, `plannedEnd|null`,
`actualStart|null`, `actualEnd|null`, `createdAt*`.

`WorkOrderTimelineItem`: `id*`, `operation*`, `createdAt*`, `userId|null`,
`userName|null`, `fromStatus|null`, `toStatus|null`, `summary|null`.

### 5.14 `WorkOrderCreate` / `WorkOrderUpdate` / тела действий
`WorkOrderCreate`: `orderType` (default `"Текущая"`, enum `Плановая`\|`Аварийная`\|`Текущая`),
`priority` (default `"Средний"`, enum `Низкий`\|`Средний`\|`Высокий`\|`Критический`),
`equipmentId*`, `maintenanceTypeId|null`, `scheduleId|null`, `crewId|null`,
`assignedTo|null`, `title*` (1..200), `description|null`, `failureReason|null`,
`plannedStart:date|null`, `plannedEnd:date|null`.
> Для `orderType="Аварийная"` обязателен `failureReason`, иначе **400** с полем.

`WorkOrderUpdate`: `title|null`, `description|null`, `priority|null`,
`orderType|null`, `maintenanceTypeId|null`, `assignedTo|null`, `failureReason|null`,
`plannedStart|null`, `plannedEnd|null` (терминальные заявки не редактируются).
`WorkOrderStatusUpdate`: `status*` (enum ниже), `reason|null`.
`AssignCrewRequest`: `crewId:int*`, `assignedTo:int|null`.
`WorkOrderComplete`: `completionReport*` (1..2000), `actualEnd:datetime|null`,
`materials: MaterialUsageItem[]` где `MaterialUsageItem`: `materialId:int*`,
`quantity:number*`.
`WorkOrderClose`: `comment:str|null` (тело целиком необязательно).

**Статусы заявки и матрица переходов** (недопустимый переход → 409):
`Создана → Назначена, Отменена`; `Назначена → В работе, Ожидает материалов, Отменена`;
`В работе → Ожидает материалов, Выполнена`; `Ожидает материалов → В работе, Выполнена`;
`Выполнена → Закрыта`; `Закрыта`, `Отменена` — терминальные.
Отмена после фактического начала (`actualStart != null`) → 409.
`/start` — из `Назначена`/`Ожидает материалов`; `/complete` — из `В работе`/`Ожидает материалов`;
`/close` — только из `Выполнена` (иначе 409).

### 5.15 `WorkOrderMaterialOut` / `WorkOrderCost`
`WorkOrderMaterialOut`: `id*`, `materialId*`, `sku|null`, `materialName|null`,
`unit|null`, `quantity:number*`, `unitPrice:number*`, `cost:number*`
(= `quantity*unitPrice`), `createdAt:datetime*`.
`WorkOrderCost`: `workOrderId*`, `number*`, `totalCost:number*`, `itemsCount:int*`,
`breakdown: WorkOrderMaterialOut[]`.

### 5.16 Аналитика
`NamedSlice`: `id:int|null`, `label:str*`, `value:number*`, `percent:number|null`.

`DashboardSummary` (все поля обязательны): `periodFrom`, `periodTo`,
`totalEquipment`, `inRepair`, `inIdle`, `activeOrders`, `ordersToday`,
`completedLast30d`, `averageCompletionHours`, `downtimeHours30d`,
`maintenancePlanPercent`, `emergencyShare`, `totalMaterialCost`,
`byStatus: NamedSlice[]`, `byWorkshop: NamedSlice[]`,
`byPriority: NamedSlice[]`, `byOrderType: NamedSlice[]`.

`AnalyticsReport`: `periodFrom`, `periodTo`, `granularity`,
`equipmentByStatus: NamedSlice[]`, `ordersByWorkshop: NamedSlice[]`,
`ordersByType: NamedSlice[]`, `ordersByPriority: NamedSlice[]`,
`trend: TrendPoint[]` (`TrendPoint`: `period*`, `created:int*`, `completed:int*`).

`DowntimeReport`: `periodFrom`, `periodTo`, `granularity`,
`timeline: DowntimePoint[]` (`period*`, `downtimeHours:number*`, `orders:int*`),
`topEquipment: EquipmentDowntimeSlice[]` (`equipmentId*`, `inventoryNumber*`,
`name*`, `workshopName|null`, `ordersCount*`, `totalDowntimeHours*`, `sharePercent*`).

`CrewRatingReport`: `periodFrom`, `periodTo`,
`crews: CrewEfficiency[]` (`crewId*`, `code*`, `name*`, `assigned*`, `completed*`,
`inTime*`, `averageCompletionHours*`, `totalDowntimeHours*`,
`totalMaterialCost*`, `rating*`).

---

## 6. Что осталось (Milestone 3)

Реализовано всё, что помечалось «ПЛАНИРУЕТСЯ» в Milestone-2-редакции этого
файла, **кроме** перечисленного ниже. Источник: `PLAN.md` §6–§7 и референс
`reference/06-Референс/api/openapi.yaml`.

### 6.1 Отчёты PDF/XLSX + временная ссылка — ПЛАНИРУЕТСЯ
| Метод | Путь | Назначение |
|---|---|---|
| POST | `/api/reports` | `{reportType, params}` → `{url, expiresAt}` (ссылка 15 с) |
| GET | `/api/reports/download/{token}` | скачать PDF/XLSX по временной ссылке |

Файл живёт `REPORT_TTL_SECONDS` (**15 с**), по истечении — `410 Gone`
(в референсе заявлен `404`; семантику зафиксировать при реализации).
Типы отчётов — PDF (ReportLab), XLSX (openpyxl). Слой `api/app/reports/` отсутствует.

### 6.2 SSE / реал-тайм — ПЛАНИРУЕТСЯ
- `GET /api/dashboard/events` (`text/event-stream`) — нет в коде.
- Ожидаемые события: `work_order.created`, `work_order.status_changed`,
  `equipment.status_changed`, `schedule.updated`, `material.low_stock`,
  ping — `dashboard.ping`. Переподключение клиента: `1 → 2 → 5 → 10 → 30 с`.
- **Обходной путь сейчас:** poll `GET /api/dashboard/summary` (например, раз в 60 с).

### 6.3 Rate limit `429` — ПЛАНИРУЕТСЯ
В референсе каждый эндпоинт декларирует `429` «Превышен предел частоты запросов».
В коде лимитера **нет** — ни один текущий эндпоинт реально не отдаёт `429`.
Клиентам обрабатывать `429` на будущее, но сейчас его не будет.

### 6.4 Регистрация пользователя — ПЛАНИРУЕТСЯ
`POST /api/auth/register` есть в референсе, в коде отсутствует. Управление
пользователями — через админский CRUD `/api/users` (`POST`, `PUT`, `PATCH /active`).

### 6.5 Внешняя документация — ПЛАНИРУЕТСЯ
Папка `docs/api/` (краткая внешняя документация с curl-примерами и сценариями,
Г.3) отсутствует; текущий `CONTRACT.md` — внутренний контракт.

### 6.6 Закрытые вопросы прежней редакции
- `GET /api/equipment/select`, `/api/work-orders/select`, `/api/materials/select`,
  `/api/crews/select`, `/api/users/select` — **реализованы**.
- `GET /api/workshops`, `/api/roles` — **реализованы**.
- Сортировка `/api/work-orders` по `createdAt|number|priority|status|plannedStart`
  — **реализована**; у `/api/equipment` сортировка по-прежнему фиксированная
  (`inventoryNumber`), произвольная — не поддерживается.
- `int`-идентификаторы (в референсе местами `uuid`) — итоговая схема **`int`**.

---

## 7. Карта: экраны клиентов → эндпоинты

### 7.1 Desktop (PySide6) — экраны из `PLAN.md` Phase 4

| Экран | Нужные эндпоинты | Сейчас есть | Чего не хватает |
|---|---|---|---|
| **Авторизация** | `POST /api/auth/login`, `GET /api/auth/me` | ✅ | — (refresh не нужен, локальное хранение токена) |
| **Дашборд** | `GET /api/dashboard/summary` | ✅ | SSE нет → poll раз в 60 с (§6.2) |
| **Оборудование** | `/api/equipment*` (+`/select`, `/status`), `GET /api/maintenance-types`, `GET /api/workshops` | ✅ | — |
| **График ТО** | `/api/maintenance-schedule*` (`/upcoming`, `/overdue`, `/{id}/plan`, `/{id}/status`), `GET /api/maintenance-types`, `GET /api/crews` | ✅ | — |
| **Заявки** | `/api/work-orders*` (список, карточка, create, `/{id}/status`, `/crew`, `/start`, `/complete`, `/close`, `/materials`, `/cost`, `/by-number`) | ✅ | — |
| **Материалы** | `/api/materials*`, `/shortages`, `/{id}/receipt`, `/select` | ✅ | — |
| **Бригады** | `/api/crews*`, `/members`, `/select` | ✅ | — |
| **Отчёты** | `POST /api/reports`, `GET /api/reports/download/{token}` | ❌ | **(ПЛАНИРУЕТСЯ)** §6.1 |
| **Уведомления** | SSE `/api/dashboard/events` | ❌ | **(ПЛАНИРУЕТСЯ)** §6.2; пока poll `/dashboard/summary` |
| **Настройки** | `GET /api/auth/me`, `GET/POST/PUT /api/users*`, `PATCH /{id}/active` | ✅ (CRUD пользователей — admin) | саморегистрация `POST /auth/register` — нет и не требуется |

### 7.2 Web (React + TS) — экраны из `PLAN.md` Phase 5

| Экран | Нужные эндпоинты | Сейчас есть | Чего не хватает |
|---|---|---|---|
| **Логин** | `POST /api/auth/login`, `GET /api/auth/me` | ✅ | — |
| **Дашборд** | `GET /api/dashboard/summary` (+ `/events` SSE) | ✅ (summary) | **SSE (ПЛАНИРУЕТСЯ)** §6.2 |
| **Аналитика** | `GET /api/analytics`, `/analytics/downtime`, `/analytics/crews` | ✅ | экспорт PNG/CSV/PDF — клиентская задача; PDF-отчёты §6.1 |
| **Заявки** | `/api/work-orders*` | ✅ | — |
| **Оборудование** | `/api/equipment*`, `/api/maintenance-types`, `/api/workshops` | ✅ | — |
| **График ТО** | `/api/maintenance-schedule*` | ✅ | — |
| **Справочники** | `/api/maintenance-types`, `/api/materials*`, `/api/crews*`, `/api/workshops`, `/api/roles`, `/api/users*` | ✅ | — |
| **Отчёты** | `/api/reports*` | ❌ | **(ПЛАНИРУЕТСЯ)** §6.1 |
| **Пользователи** | `/api/users*` (+ `/active`, `/select`) | ✅ | — |

---

## 8. Пробелы (что нужно клиентам, но API не отдаёт)

Приоритет по `PLAN.md` §7: **P0** — без этого нет зачёта, **P1** — до 90+,
**P2** — косметика. Ниже — **только реально отсутствующее**.

| # | Пробел | Приоритет | Затрагивает | Опорная модель/таблица |
|--:|---|---|---|---|
| 1 | **Отчёты** PDF/XLSX с временной ссылкой 15 с (`POST /api/reports`, `GET /api/reports/download/{token}`; `410` по TTL) | **P1** | Desktop «Отчёты», Web «Отчёты» | слой `api/app/reports/` |
| 2 | **SSE** `/api/dashboard/events` + события изменений | **P1** | Desktop «Уведомления», Web «Дашборд» | `core/events.py` (нет) |
| 3 | **429 (rate limit)** — в референсе заявлен на всех путях | **P1** | оба клиента (обработка) | middleware лимитера (нет) |
| 4 | **`POST /api/auth/register`** — саморегистрация (есть в референсе) | **P2** | Web «Логин» (если нужна) | `users` |
| 5 | **Документ `docs/api/`** (Г.3) — внешняя документация рядом с контрактом | **P2** | зачёт/сдача | — |

Мелкие ограничения контракта (не пробелы, но влияют на UI):
- **Сортировка `/api/equipment`** — только по `inventoryNumber`; у `/api/work-orders`
  сортировка по 5 полям. Если нужна сортировка колонок оборудования — доработка.
- **`410 Gone` для отчётов** — в референсе `404`, в `ARCHITECTURE.md` §7 `410`;
  зафиксировать одну семантику при реализации отчётов.
- **Роль `crew` vs `crew_member`** — фактический код в БД/коде `crew_member`;
  маппинг ролей в UI строить по нему.
