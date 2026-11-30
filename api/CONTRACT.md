# ТОиР-Проф 2027 — контракт REST API

> Источник истины: живая схема `GET /api/openapi.json` (снята с запущенного
> `app.main:app`, FastAPI 0.165 / Pydantic 2.14) и реальные проверки через
> `curl`. Всё, что помечено **ПЛАНИРУЕТСЯ**, отсутствует в коде сейчас — это
> противоречия/долги Milestone 2–3 (см. также `PLAN.md` §6 Phase 2, §7; и
> `docs/ARCHITECTURE.md`).
>
> Обозначения статусов:
> - **готово** — эндпоинт реально отвечает на запущенном API (проверено).
> - **ПЛАНИРУЕТСЯ** — описан в референсе `reference/06-Референс/api/openapi.yaml`
>   и/или `PLAN.md`, но в коде отсутствует.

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
| CORS | `CORS_ORIGINS` по умолчанию `http://localhost:5173,http://127.0.0.1:5173`; `allow_credentials=true`, методы `GET/POST/PUT/PATCH/DELETE/OPTIONS`, все заголовки |

> **Важно про `openapi.json`.** Официальные ответы FastAPI в файле помечены как
> `422 HTTPValidationError`, но **фактически** любая ошибка валидации запроса
> перехватывается обработчиком и отдаётся как **400 `VALIDATION_ERROR`** в
> конверте (см. §3). Схема `HTTPValidationError` в `openapi.json` — артефакт
> генерации, клиентам на него ориентироваться не нужно: читать тело по §3.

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
  (у `VALIDATION_ERROR` — объект с полями ошибки).
- Тип `Envelope<T>` в схеме (`schemas/common.py`), обёртка над любым DTO.

### `Page<T>` (постраничная выдача, лежит в `data`)
| Поле | Тип | Обяз. | Описание |
|---|---|:--:|---|
| `items` | `T[]` | * | элементы текущей страницы |
| `total` | `int` | * | всего записей |
| `page` | `int` | * | текущая страница (с 1) |
| `pageSize` | `int` | * | размер страницы |
| `totalPages` | `int` | * | вычисляется сервером: `ceil(total/pageSize)` |

---

## 3. Коды ошибок

Все ошибки — в том же конверте. Полная таблица `error_code`, которые реально
встречаются в `app/core/errors.py`, `rbac.py`, `security.py`, роутерах:

| HTTP | `error_code` | Когда | `data` |
|---:|---|---|---|
| 400 | `VALIDATION_ERROR` | не пройдена валидация тела/query/path; бизнес-валидация (даты, дата списания, неверный `status` в фильтре) | `{field, errors:[{field,message}]}` |
| 401 | `UNAUTHORIZED` | нет токена / пользователь из токена не найден | `null` |
| 401 | `INVALID_CREDENTIALS` | неверный email/пароль при логине | `null` |
| 401 | `TOKEN_EXPIRED` | срок JWT истёк | `null` |
| 401 | `INVALID_TOKEN` | токен битый / нет `sub` / неверная подпись | `null` |
| 403 | `FORBIDDEN` | роль не та; мастер чужого цеха; у мастера нет цеха | `null` |
| 403 | `USER_DISABLED` | `is_active=false` | `null` |
| 404 | `NOT_FOUND` | объект по id не найден (оборудование, вид ТО) | `null` |
| 404 | `HTTP_404` | роут не найден (fallback Starlette) | `null` |
| 405 | `HTTP_405` | метод не поддерживается на пути | `null` |
| 409 | `CONFLICT` | UNIQUE/FK/CHECK БД; бизнес-конфликты (удаление с зависимостями, деактивация вида ТО с активным графиком, смена статуса списанного) | `null` |
| 500 | `INTERNAL_ERROR` | непредвиденная ошибка (без стектрейса клиенту) | `null` |

> Fallback для любых `StarletteHTTPException`: `error_code = "HTTP_<status>"`
> (например `HTTP_404`, `HTTP_405`). Эндпоинтов с `410`/`429` сейчас **нет**
> (см. §6 — ПЛАНИРУЕТСЯ).

### Примеры тел (реальные ответы)

**400 VALIDATION_ERROR** (недостаёт полей при создании оборудования):
```json
{"success":false,"data":{"field":"inventoryNumber","errors":[{"field":"inventoryNumber","message":"обязательное поле"},{"field":"workshopId","message":"обязательное поле"},{"field":"commissionDate","message":"обязательное поле"},{"field":"startDate","message":"обязательное поле"}]},"message":"Поле 'inventoryNumber': обязательное поле","error_code":"VALIDATION_ERROR"}
```

**400 VALIDATION_ERROR** (query-параметр не число):
```json
{"success":false,"data":{"field":"page","errors":[{"field":"page","message":"должно быть целым числом"}]},"message":"Поле 'page': должно быть целым числом","error_code":"VALIDATION_ERROR"}
```

**401 UNAUTHORIZED** (нет токена):
```json
{"success":false,"data":null,"message":"Требуется авторизация: передайте Bearer-токен","error_code":"UNAUTHORIZED"}
```

**401 INVALID_CREDENTIALS** (логин):
```json
{"success":false,"data":null,"message":"Неверный email или пароль","error_code":"INVALID_CREDENTIALS"}
```

**401 INVALID_TOKEN**:
```json
{"success":false,"data":null,"message":"Некорректный токен авторизации","error_code":"INVALID_TOKEN"}
```

**403 FORBIDDEN** (мастер чужого цеха):
```json
{"success":false,"data":null,"message":"Доступ к оборудованию другого цеха запрещён","error_code":"FORBIDDEN"}
```

**403 FORBIDDEN** (роль не подходит):
```json
{"success":false,"data":null,"message":"Недостаточно прав: требуется роль admin/engineer/master","error_code":"FORBIDDEN"}
```

**404 NOT_FOUND**:
```json
{"success":false,"data":null,"message":"Оборудование не найден","error_code":"NOT_FOUND"}
```

**404 HTTP_404** (нет роута):
```json
{"success":false,"data":null,"message":"Объект не найден","error_code":"HTTP_404"}
```

**405 HTTP_405**:
```json
{"success":false,"data":null,"message":"Method Not Allowed","error_code":"HTTP_405"}
```

> Обработка 400 в клиентах: подсветить поля из `data.errors[].field` и показать
> `data.errors[].message`. `message` — общее сообщение (первая ошибка).

---

## 4. Таблица эндпоинтов (реально работающие)

Всего **13 операций** на **8 путях** (снято из живого `openapi.json`).

Легенда ролей: `—` = без токена; `any` = любой авторизованный;
`admin/engineer/master` = роли с записью (`EQUIPMENT_WRITE_ROLES`);
`admin/engineer` = справочники (`REFERENCE_WRITE_ROLES`);
`master@ws` = мастер ограничен своим цехом.

| # | Метод | Путь | Назначение | Роль | Query | Тело | Успех | Ошибки | Статус |
|--:|---|---|---|---|---|---|---|---|---|
| 1 | GET | `/api/health` | health-check + БД | — | — | — | 200 `Envelope<HealthStatus>` | — | готово |
| 2 | POST | `/api/auth/login` | вход, выдача JWT | — | — | `LoginRequest` | 200 `Envelope<TokenResponse>` | 400, 401 `INVALID_CREDENTIALS`, 403 `USER_DISABLED` | готово |
| 3 | GET | `/api/auth/me` | профиль текущего | any | — | — | 200 `Envelope<UserMe>` | 401, 403 `USER_DISABLED` | готово |
| 4 | GET | `/api/equipment` | список + фильтры + пагинация | any; `master@ws` | `workshopId`,`status`,`search`,`criticality`,`includeRetired`,`page`,`pageSize` | — | 200 `Envelope<Page<EquipmentShort>>` | 400 (status/page…), 401, 403 | готово |
| 5 | GET | `/api/equipment/{equipment_id}` | карточка + история + заявки | any; `master@ws` | — | — | 200 `Envelope<EquipmentDetail>` | 401, 403, 404 | готово |
| 6 | POST | `/api/equipment` | создание оборудования | admin/engineer/master (`master@ws`) | — | `EquipmentCreate` | **201** `Envelope<EquipmentDetail>` | 400, 401, 403, 409 (дубль `inventoryNumber`) | готово |
| 7 | PUT | `/api/equipment/{equipment_id}` | частичное обновление | admin/engineer/master (`master@ws`) | — | `EquipmentUpdate` | 200 `Envelope<EquipmentDetail>` | 400, 401, 403, 404, 409 | готово |
| 8 | DELETE | `/api/equipment/{equipment_id}` | удаление | admin/engineer/master (`master@ws`) | — | — | 200 `Envelope<null>` | 401, 403, 404, 409 (заявки/график) | готово |
| 9 | PATCH | `/api/equipment/{equipment_id}/status` | смена статуса | admin/engineer/master (`master@ws`) | — | `EquipmentStatusUpdate` | 200 `Envelope<EquipmentDetail>` | 400, 401, 403, 404, 409 (списанное) | готово |
| 10 | GET | `/api/maintenance-types` | справочник видов ТО | any | `includeInactive` (bool, default false) | — | 200 `Envelope<MaintenanceTypeOut[]>` | 401 | готово |
| 11 | POST | `/api/maintenance-types` | создание вида ТО | admin/engineer | — | `MaintenanceTypeCreate` | **201** `Envelope<MaintenanceTypeOut>` | 400, 401, 403, 409 (дубль `code`) | готово |
| 12 | PUT | `/api/maintenance-types/{type_id}` | изменение | admin/engineer | — | `MaintenanceTypeUpdate` | 200 `Envelope<MaintenanceTypeOut>` | 400, 401, 403, 404, 409 (деактивация с активным графиком) | готово |
| 13 | DELETE | `/api/maintenance-types/{type_id}` | удаление | admin/engineer | — | — | 200 `Envelope<null>` | 401, 403, 404, 409 (используется) | готово |

### Детали параметров запросов

**GET `/api/equipment`** (query, все необязательные):

| Параметр (alias) | Тип | Ограничения | По умолчанию | Примечание |
|---|---|---|---|---|
| `workshopId` | int | `> 0`, nullable | — | мастеру подменяется своим цехом; чужой → 403 |
| `status` | str | одно из 4 статусов | — | иное → 400 `VALIDATION_ERROR` |
| `search` | str | `maxLength 100` | — | ILIKE по `inventoryNumber` и `name` |
| `criticality` | int | `1..5` | — | |
| `includeRetired` | bool | — | `false` | `false` — скрывает «Выведено из эксплуатации» |
| `page` | int | `>= 1` | `1` | |
| `pageSize` | int | `1..100` | `25` | |

Сортировка списка фиксированная: по `inventoryNumber` (ASC).

---

## 5. Модели данных (DTO)

Получены из реального `openapi.json`. `*` — обязательное поле в ответе
(или в теле создания). Алиасы = имена в JSON.

### 5.1 `HealthStatus` (ответ `/api/health`)
| Поле | Тип | Обяз. | Прим. |
|---|---|:--:|---|
| `status` | str | | всегда `"ok"` (default) |
| `service` | str | * | `"toirprof-api"` |
| `version` | str | * | `"0.1.0"` |
| `database` | str | * | `"ok"` \| `"error"` |

### 5.2 `LoginRequest` (тело `POST /api/auth/login`)
| Поле | Тип | Обяз. | Ограничения |
|---|---|:--:|---|
| `email` | str | * | 3..120 |
| `password` | str | * | 1..200 |

### 5.3 `TokenResponse` (`data` при логине)
| Поле | Тип | Обяз. | Прим. |
|---|---|:--:|---|
| `accessToken` | str | * | JWT (HS256) |
| `tokenType` | str | | default `"bearer"` |
| `expiresIn` | int | * | секунды жизни токена (28800 при 480 мин) |
| `user` | `UserMe` | * | профиль |

### 5.4 `UserMe` (профиль; `data` у `/auth/me` и `user` в `TokenResponse`)
| Поле | Тип | Обяз. | Прим. |
|---|---|:--:|---|
| `id` | int | * | |
| `email` | str | * | |
| `phone` | str\|null | | |
| `lastName` | str | * | |
| `firstName` | str | * | |
| `middleName` | str\|null | | |
| `fullName` | str | * | ФИО одной строкой |
| `role` | str | * | код роли: `admin`\|`manager`\|`engineer`\|`master`\|`crew_member` |
| `roleName` | str | * | русское название роли |
| `workshopId` | int\|null | | |
| `workshopName` | str\|null | | |
| `isActive` | bool | * | |
| `crews` | str[] | | русские названия бригад (по умолчанию `[]`) |

> **Расхождение документации:** `ARCHITECTURE.md`/`PLAN.md` называют роль
> «члена бригады» `crew`, а в БД (`04_seed.sql`) и `rbac.py` фактический код —
> **`crew_member`**. Клиенты должны опираться на `crew_member`.

### 5.5 `EquipmentShort` (элемент списка)
| Поле | Тип | Обяз. |
|---|---|:--:|
| `id` | int | * |
| `inventoryNumber` | str | * |
| `name` | str | * |
| `model` | str\|null | |
| `workshopId` | int | * |
| `workshopName` | str\|null | |
| `status` | str | * |
| `criticality` | int | * |
| `commissionDate` | date | * |

### 5.6 `EquipmentDetail` (= `EquipmentShort` + ниже)
| Поле | Тип | Обяз. | Прим. |
|---|---|:--:|---|
| `serialNumber` | str\|null | | |
| `manufacturer` | str\|null | | |
| `startDate` | date | * | > `commissionDate`, `<= today` |
| `decommissionDate` | date\|null | | NULL если статус ≠ «Выведено…» |
| `warrantyUntil` | date\|null | | |
| `passportUrl` | str\|null | | |
| `notes` | str\|null | | |
| `createdAt` | datetime | * | |
| `updatedAt` | datetime | * | |
| `isDecommissioned` | bool | * | |
| `statusHistory` | `StatusHistoryItem[]` | | по убыванию `changedAt` |
| `workOrders` | `WorkOrderShort[]` | | по убыванию `createdAt` |

`status` ∈ `"В работе"` \| `"В ремонте"` \| `"В простое"` \| `"Выведено из эксплуатации"`.

### 5.7 `StatusHistoryItem`
| Поле | Тип | Обяз. |
|---|---|:--:|
| `id` | int | * |
| `status` | str | * |
| `changedAt` | datetime | * |
| `changedBy` | int\|null | |
| `reason` | str\|null | |

### 5.8 `WorkOrderShort` (вложен в карточку оборудования)
| Поле | Тип | Обяз. |
|---|---|:--:|
| `id` | int | * |
| `number` | str | * |
| `title` | str | * |
| `status` | str | * |
| `priority` | str | * |
| `orderType` | str | * |
| `plannedStart` | date\|null | |
| `plannedEnd` | date\|null | |
| `actualStart` | datetime\|null | |
| `actualEnd` | datetime\|null | |
| `createdAt` | datetime | * |

### 5.9 `EquipmentCreate` (тело POST)
| Поле | Тип | Обяз. | Ограничения |
|---|---|:--:|---|
| `inventoryNumber` | str | * | 1..30 |
| `name` | str | * | 1..150 |
| `model` | str\|null | | ≤100 |
| `serialNumber` | str\|null | | ≤60 |
| `manufacturer` | str\|null | | ≤120 |
| `workshopId` | int | * | `> 0`; мастер — только свой |
| `commissionDate` | date | * | |
| `startDate` | date | * | `>= commissionDate`, `<= today` |
| `status` | enum | | default `"В работе"`; нельзя `"Выведено из эксплуатации"` при создании |
| `criticality` | int | | default 3, `1..5` |
| `warrantyUntil` | date\|null | | |
| `passportUrl` | str\|null | | ≤300 |
| `notes` | str\|null | | |

### 5.10 `EquipmentUpdate` (тело PUT; все поля необязательны)
Те же поля, что в `EquipmentCreate`, **кроме** `status` (меняется только через
`PATCH /status`). Все `T|null`; передаются только изменяемые. Поведение —
«частичное обновление» (`exclude_unset`). `workshopId=null` → 400.

### 5.11 `EquipmentStatusUpdate` (тело PATCH `/status`)
| Поле | Тип | Обяз. | Прим. |
|---|---|:--:|---|
| `status` | enum | * | 4 статуса |
| `reason` | str\|null | | ≤500 |
| `decommissionDate` | date\|null | | нужна при `"Выведено из эксплуатации"`; иначе default today; `> commissionDate` |

### 5.12 `MaintenanceTypeOut`
| Поле | Тип | Обяз. |
|---|---|:--:|
| `id` | int | * |
| `code` | str | * |
| `name` | str | * |
| `description` | str\|null | |
| `intervalDays` | int\|null | |
| `intervalHours` | int\|null | |
| `plannedDurationHours` | number | * |
| `requiresShutdown` | bool | * |
| `isActive` | bool | * |
| `usageCount` | int | | default 0; число записей в графике |

### 5.13 `MaintenanceTypeCreate` / `MaintenanceTypeUpdate`
| Поле | Create | Update | Ограничения |
|---|---|---|---|
| `code` | * | opt | 1..20, уникален |
| `name` | * | opt | 1..120 |
| `description` | opt | opt | |
| `intervalDays` | opt | opt | `> 0` |
| `intervalHours` | opt | opt | `> 0` |
| `plannedDurationHours` | opt | opt | `>= 0`, default 0 (Decimal/число) |
| `requiresShutdown` | opt | opt | default `true` |
| `isActive` | opt | opt | default `true`; `false` при активном графике → 409 |

---

## 6. Что ПЛАНИРУЕТСЯ (Milestone 2–3)

Источник: `reference/06-Референс/api/openapi.yaml` (**39 путей**, из них **13**
совпадают с реализованными), `PLAN.md` §6 Phase 2 (пункты 5–12), §7 (P0/P1/P2).

Ниже — недостающие эндпоинты референса, сгруппированные. Поля DTO — по
реальным колонкам моделей (`app/models/*`).

### 6.1 Справочники (PLAN §6 Phase 2 п.5) — ПЛАНИРУЕТСЯ
| Метод | Путь | Назначение | Роль (предп.) |
|---|---|---|---|
| GET | `/api/workshops`* | цеха (для фильтров/форм) | any |
| GET | `/api/roles`* | роли | any |
| GET | `/api/crews` | бригады, `?workshopId` | any |
| GET | `/api/crews/select` | краткий список для выпадающего | any |
| GET | `/api/crews/{id}` | карточка бригады | any |
| POST/PUT/DELETE | `/api/crews` / `/{id}` | CRUD бригад | admin |
| GET/POST/DELETE | `/api/crews/{id}/members` / `/{userId}` | состав бригады | admin |
| GET | `/api/materials` | материалы, фильтры, пагинация | any |
| GET | `/api/materials/select` | для выпадающего | any |
| GET | `/api/materials/{id}` | карточка | any |
| GET | `/api/materials/shortages` | дефицит (`stock < min_stock`) | any |
| POST | `/api/materials/{id}/receipt` | приход на склад | engineer/admin |
| GET/POST/PUT/DELETE | `/api/users`* / `/{id}` | пользователи | admin |
| GET | `/api/equipment/select` | краткий список оборудования для выпадающего | any |

`*` в референсе этих путей нет — это необходимые клиентам справочники.

`Material` (по модели): `id:int`, `sku:str`, `name:str`, `unit:str`,
`stock:number`, `minStock:number`, `location:str|null`, `price:number`,
`supplier:str|null`, `isActive:bool`, `createdAt`, `updatedAt`.

`Crew` (по модели): `id:int`, `code:str`, `name:str`, `specialty:str|null`,
`workshopId:int|null`, `workshopName:str|null`, `isActive:bool`, `createdAt`,
`members:[]`.

`User` (публичные поля по модели / `UserMe`): `id`, `email`, `phone`,
`lastName`, `firstName`, `middleName|null`, `fullName`, `role`, `roleName`,
`workshopId|null`, `workshopName|null`, `isActive`, `crews[]`, `birthDate|null`
(`birth_date` — поле 30 %-модификации), `registeredAt`.

### 6.2 График ТО (PLAN §6 Phase 2 п.6) — ПЛАНИРУЕТСЯ
| Метод | Путь | Назначение |
|---|---|---|
| GET | `/api/maintenance-schedule` | список с фильтрами (`equipmentId`,`status`,`from`,`to`,`crewId`) |
| GET | `/api/maintenance-schedule/{id}` | карточка записи |
| POST/PUT | `/api/maintenance-schedule` / `/{id}` | создать/изменить |
| POST | `.../{id}/plan` | назначить (дата/бригада) |
| POST | `.../{id}/complete` | выполнить |
| — | `.../upcoming` / `.../overdue` | выборки ближайших/просроченных (из `PLAN`) |

`MaintenanceSchedule` (модель): `id:int`, `equipmentId:int`, `equipmentName`,
`maintenanceTypeId:int`, `maintenanceTypeName`, `plannedDate:date`,
`status:str` (`"Запланировано"` и др.), `crewId:int|null`, `crewName|null`,
`completedDate:date|null`, `workOrderId:int|null`, `notes:str|null`,
`createdAt`, `updatedAt`. Статусы «активные»: `Запланировано, Назначено,
Выполняется, Просрочено`.

### 6.3 Заявки (PLAN §6 Phase 2 п.7) — ПЛАНИРУЕТСЯ
| Метод | Путь | Назначение |
|---|---|---|
| GET | `/api/work-orders` | список + фильтры + сортировка + пагинация |
| GET | `/api/work-orders/select` | краткий список |
| GET | `/api/work-orders/{id}` | карточка |
| GET | `/api/work-orders/by-number/{number}` | поиск по номеру `Z-YYYY-NNNN` |
| POST | `/api/work-orders` | создание (номер генерирует триггер) |
| PUT/PATCH | `/api/work-orders/{id}` | изменить |
| POST | `.../{id}/crew` | назначить бригаду |
| POST | `.../{id}/start` | старт |
| POST | `.../{id}/complete` | завершение (списание материалов) |
| POST | `.../{id}/status` | смена статуса |
| POST | `.../{id}/materials` | списать/добавить материал |
| GET | `.../{id}/cost` | стоимость материалов/заявки |

`WorkOrder` (модель): `id:int`, `number:str`, `orderType:str`,
`equipmentId:int`, `equipmentName`, `maintenanceTypeId:int|null`,
`scheduleId:int|null`, `crewId:int|null`, `createdBy:int`, `assignedTo:int|null`,
`priority:str`, `status:str`, `title:str`, `description:str|null`,
`failureReason:str|null`, `plannedStart:date|null`, `plannedEnd:date|null`,
`actualStart:datetime|null`, `actualEnd:datetime|null`, `downtimeHours:number|null`,
`completionReport:str|null`, `closedAt:datetime|null`, `createdAt`, `updatedAt`,
`materials:[]`, `cost:number`.

Жизненный цикл (`ARCHITECTURE.md` §5): `Создана → Назначена → В работе →
Выполнена → Закрыта` (+ `Ожидает материалов`, `Отменена` до `actual_start`).

`WorkOrderMaterial`: `id`, `workOrderId`, `materialId`, `materialName`,
`quantity:number`, `unitPrice:number`, `cost:number` (= `quantity*unitPrice`,
вычисляемая), `createdAt`.

### 6.4 Аналитика и дашборд (PLAN §6 Phase 2 п.8) — ПЛАНИРУЕТСЯ
| Метод | Путь | Назначение |
|---|---|---|
| GET | `/api/dashboard/summary?from&to` | KPI за период: карточки, срезы по цехам/статусам/месяцам |
| GET | `/api/dashboard/events?from&to` | **SSE**-поток обновлений (`text/event-stream`, `dashboard.ping`) |
| GET | `/api/analytics?from&to&workshopId&...` | простои, топ-5, эффективность бригад, материалы, выполнение ТО |

Для Web-дашборда (§5 PLAN): 6 KPI, 2 круговые, 2 столбчатые, линейный график,
топ-5, таблица 10 заявок, блок нарушений; автообновление 60 с (через SSE или poll).

### 6.5 Отчёты (PLAN §6 Phase 2 п.9, P1) — ПЛАНИРУЕТСЯ
| Метод | Путь | Назначение |
|---|---|---|
| POST | `/api/reports` | `{reportType, params}` → `{url, expiresAt}` (ссылка 15 с) |
| GET | `/api/reports/download/{token}` | скачать файл (PDF/XLSX) по временной ссылке |

Поведение (референс + `ARCHITECTURE.md` §7): файл живёт `REPORT_TTL_SECONDS`
(**15 с**), по истечении — `410 Gone` (в `openapi.yaml` заявлен `404`;
уточнить при реализации). Типы отчётов — PDF (ReportLab) и XLSX (openpyxl).

### 6.6 SSE / реал-тайм (PLAN §6 Phase 2 п.10, `ARCHITECTURE.md` §6) — ПЛАНИРУЕТСЯ
- `GET /api/dashboard/events` (SSE). События: `work_order.created`,
  `work_order.status_changed`, `equipment.status_changed`, `schedule.updated`,
  `material.low_stock`, ping — `dashboard.ping`.
- Переподключение клиента: `1 → 2 → 5 → 10 → 30 с`, индикатор соединения.

### 6.7 Rate limit 429 (PLAN §6 Phase 2 п.11) — ПЛАНИРУЕТСЯ
В референсе каждый эндпоинт декларирует `429` «Превышен предел частоты запросов».
В коде лимитера **нет** — ни один текущий эндпоинт реально не отдаёт `429`.

### 6.8 Регистрация пользователя — ПЛАНИРУЕТСЯ
`POST /api/auth/register` есть в референсе; в коде отсутствует (управление
пользователями — через админский CRUD `/api/users`).

### 6.9 Прочее из референса — ПЛАНИРУЕТСЯ
- `POST /api/equipment/{id}/...` на базе `uuid` в референсе vs **`int`** в
  реализации — клиентам ориентироваться на `int` (реальная схема).
- `GET /api/equipment/select`, `GET /api/work-orders/select`, `GET /api/materials/select`,
  `GET /api/crews/select` — лёгкие списки для комбобоксов.
- `GET /api/equipment` в референсе имеет сортировку/`includeRetired`; реализация
  сортировку по произвольному полю не поддерживает (только по `inventoryNumber`).

---

## 7. Карта: экраны клиентов → эндпоинты

### 7.1 Desktop (PySide6) — экраны из `PLAN.md` Phase 4

| Экран | Нужные эндпоинты | Сейчас есть | Чего не хватает |
|---|---|---|---|
| **Авторизация** | `POST /api/auth/login`, `GET /api/auth/me` | ✅ | «запомнить меня», refresh — не нужны (только локальное хранение токена) |
| **Дашборд** | `GET /api/dashboard/summary` (+SSE) | ❌ | **весь дашборд (ПЛАНИРУЕТСЯ)**; сейчас можно собрать из `/api/equipment` только косвенно |
| **Оборудование** | `GET /api/equipment`, `GET /{id}`, `POST`, `PUT`, `DELETE`, `PATCH /status`, `GET /api/maintenance-types`, `GET /api/workshops`(план) | ✅ (кроме цехов) | справочник цехов для формы/фильтра (ПЛАНИРУЕТСЯ: `/api/workshops`) |
| **График ТО** | `/api/maintenance-schedule*`, `GET /api/maintenance-types`, `/api/crews`(план), `POST /api/work-orders` | ❌ (только `/maintenance-types`) | **весь график (ПЛАНИРУЕТСЯ)**; справочники бригад/цехов |
| **Заявки** | `/api/work-orders*` incl. lifecycle, materials, cost | ❌ | **все заявки (ПЛАНИРУЕТСЯ)**; только `workOrders[]` в карточке оборудования |
| **Материалы** | `/api/materials*`, `/shortages`, `/{id}/receipt` | ❌ | **весь модуль (ПЛАНИРУЕТСЯ)** |
| **Бригады** | `/api/crews*`, `/members` | ❌ | **весь модуль (ПЛАНИРУЕТСЯ)**; `crews[]` есть только в профиле |
| **Отчёты** | `POST /api/reports`, `GET /api/reports/download/{token}` | ❌ | **(ПЛАНИРУЕТСЯ)** |
| **Уведомления** | SSE (`/api/dashboard/events`) или poll аналитики | ❌ | **SSE (ПЛАНИРУЕТСЯ)**; либо периодический poll существующих |
| **Настройки** | `GET /api/auth/me` (профиль); `/api/users`(план для админа) | частично | управление пользователем (ПЛАНИРУЕТСЯ); пользовательские настройки — локально |

### 7.2 Web (React + TS) — экраны из `PLAN.md` Phase 5

| Экран | Нужные эндпоинты | Сейчас есть | Чего не хватает |
|---|---|---|---|
| **Логин** | `POST /api/auth/login`, `GET /api/auth/me` | ✅ | — |
| **Дашборд** | `GET /api/dashboard/summary`, `GET /api/dashboard/events` (SSE) | ❌ | **дашборд + SSE (ПЛАНИРУЕТСЯ)** |
| **Аналитика** | `GET /api/analytics?…` + экспорт PNG/CSV/PDF | ❌ | **аналитика (ПЛАНИРУЕТСЯ)**; экспорт аналитики (P1) |
| **Заявки** | `/api/work-orders*` | ❌ | **все заявки (ПЛАНИРУЕТСЯ)** |
| **Оборудование** | `/api/equipment*`, `/api/maintenance-types`, `/api/workshops`(план) | ✅ (кроме цехов) | справочник цехов (ПЛАНИРУЕТСЯ) |
| **График ТО** | `/api/maintenance-schedule*` | ❌ | **график (ПЛАНИРУЕТСЯ)** |
| **Справочники** | `/api/maintenance-types` ✅; `/api/materials*`, `/api/crews*`, `/api/workshops`, `/api/roles` | частично | материалы/бригады/цеха/роли (ПЛАНИРУЕТСЯ) |
| **Отчёты** | `/api/reports*` | ❌ | **(ПЛАНИРУЕТСЯ)** |
| **Пользователи** | `/api/users*` | ❌ | **CRUD пользователей (ПЛАНИРУЕТСЯ)** |

---

## 8. Пробелы (что нужно клиентам, но API не отдаёт)

Приоритет по `PLAN.md` §7: **P0** — без этого нет зачёта, **P1** — до 90+,
**P2** — косметика. Все пункты ниже в коде **отсутствуют**.

| # | Пробел | Приоритет | Затрагивает | Опорная модель/таблица |
|--:|---|---|---|---|
| 1 | **Заявки**: список/карточка/создание (авто-номер)/назначение/старт/завершение/закрытие/стоимость | **P0** | Desktop «Заявки», Web «Заявки», дашборд | `work_orders`, `work_order_materials`, `work_order_counters` |
| 2 | **График ТО**: список, фильтры, `upcoming`/`overdue`, создание заявки из записи | **P0** | Desktop «График ТО», Web «График» | `maintenance_schedule` |
| 3 | **Аналитика/дашборд**: `/api/dashboard/summary`, `/api/analytics` | **P0** | Desktop «Дашборд», Web «Дашборд»/«Аналитика» | агрегаты по `work_orders`, `equipment`, `maintenance_schedule` |
| 4 | **Справочники для форм**: цеха (`/api/workshops`), бригады (`/api/crews*`), материалы (`/api/materials*`), роли (`/api/roles`), `/select`-списки | **P0/P1** | оборудование (выбор цеха), заявки, график, все фильтры | `workshops`, `crews`, `materials`, `roles` |
| 5 | **Пользователи** (`/api/users*`): CRUD, деактивация | **P0** (Web «Пользователи») | Web «Пользователи», Desktop «Настройки» (админ) | `users` |
| 6 | **Отчёты** PDF/XLSX с временной ссылкой 15 с | **P1** | Desktop «Отчёты», Web «Отчёты» | слой `api/app/reports/` |
| 7 | **SSE** `/api/dashboard/events` + события изменений | **P1** | Desktop «Уведомления», Web «Дашборд»/уведомления | `core/events.py` (ПЛАНИРУЕТСЯ) |
| 8 | **429 (rate limit)** — в референсе заявлен на всех путях | **P1** | оба клиента (обработка) | middleware лимитера |
| 9 | **Материалы**: `/api/materials*`, `/shortages`, `/{id}/receipt` | **P1** | Desktop «Материалы», Web «Справочники» | `materials` |
| 10 | **Бригады**: `/api/crews*`, состав `/members` | **P1** | Desktop «Бригады», заявки (назначение) | `crews`, `crew_members` |

Дополнительно (P2 / мелкие, но влияют на контракт):
- **Сортировка списков** по произвольным полям (сейчас у `/api/equipment` — только
  `inventoryNumber`) — клиенты с сортировкой колонок.
- **`GET /api/auth/register`** — если нужна саморегистрация (в референсе есть).
- **Исправление рассинхрона ролей**: `crew` (доки) vs `crew_member` (БД/код) —
  не API-пробел, но влияет на маппинг ролей в UI.
- **`410 Gone` для отчётов** — в референсе заявлен `404`, в `ARCHITECTURE.md` §7 —
  `410`; зафиксировать одну семантику в контракте отчётов.
- **Документ `docs/api/`** (Г.3, 1.6 балла) — нужна краткая внешняя документация
  рядом с этим `CONTRACT.md` (примеры curl, сценарии).
