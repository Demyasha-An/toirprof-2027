# ТОиР-Проф 2027 — контракт REST API

> Источник истины: живая схема `GET /api/openapi.json`, снятая с запущенного
> `app.main:app` (FastAPI / Pydantic 2) на момент **завершения Milestone 3**,
> и реальные проверки через запущенный API. Схема также выложена в
> `docs/api/openapi.json` (та же, что отдаёт живой сервер).
>
> Обозначения статусов:
> - **готово** — эндпоинт реально отвечает на запущенном API (проверено и/или
>   покрыт тестом). На текущем снимке собрано и проходит **151 тест**.
> - **ПЛАНИРУЕТСЯ** — описан в референсе `reference/06-Референс/api/openapi.yaml`
>   и/или `PLAN.md`, но в коде отсутствует.

## Состояние на Milestone 3

- Реализовано: **51 путь**, **71 операция** (метод+путь).
- Сверх Milestone 2 добавлены: отчёты PDF/XLSX с временной ссылкой
  (`/api/reports*`), SSE-поток (`/api/dashboard/events`), rate limit → `429`,
  самостоятельная регистрация `POST /api/auth/register`.
- Тесты: `tests/` — **151 passed** (в т.ч. `test_reports`, `test_events`,
  `test_work_orders`, `test_analytics`, `test_ratelimit`, `test_register`).
- Публичная схема: `docs/api/openapi.json` (51 путь / 71 операция).
- Функциональных пробелов P0/P1 не осталось; см. §6 (только P2 и ограничения
  реализации: один воркер, состояние лимитера/отчётов/SSE — в памяти процесса).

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
| OpenAPI JSON | `/api/openapi.json` (копия — `docs/api/openapi.json`) |
| Версия API | `0.1.0` (`APP_VERSION` в `app/main.py`) |
| CORS | `CORS_ORIGINS` по умолчанию `http://localhost:5173,http://127.0.0.1:5173`; `allow_credentials=true`, все методы, все заголовки |
| Rate limit | `RATE_LIMIT_ENABLED` (default **true**), `RATE_LIMIT_PER_MINUTE` (default **120**); окно 60 с на клиента; превышение → `429` + `Retry-After` |
| Отчёты | `REPORT_TTL_SECONDS` (default **15 с**; TTL стартует после записи файла), каталог файлов `api/var/reports` (`REPORT_DIR`) |
| SSE | `SSE_HEARTBEAT_SECONDS` (default **15 с**); поток фильтруется по цеху пользователя |

> **Важно про `openapi.json`.** Официальные ответы FastAPI в файле помечены как
> `422 HTTPValidationError`, но **фактически** любая ошибка валидации запроса
> перехватывается обработчиком и отдаётся как **400 `VALIDATION_ERROR`** в
> конверте (см. §3). Схема `HTTPValidationError` — артефакт генерации; клиентам
> читать тело по §3.
>
> **`429` в `openapi.json` отсутствует** (это middleware, а не ответ роута) —
> обрабатывать по §3 на любом эндпоинте. `410` объявлен только у отчётов.

---

## 1. Аутентификация

### Формат заголовка
```
Authorization: Bearer <accessToken>
```
- Все эндпоинты, кроме `GET /api/health`, `POST /api/auth/login`,
  `POST /api/auth/register` и `GET /api/reports/download/{token}`,
  требуют токен. SSE-поток принимает токен также в `?token=`; query-токен
  проверяется той же функцией, что и заголовок (подпись, срок, активность
  пользователя), при наличии `Authorization: Bearer` заголовок приоритетнее.
- Токен — JWT, алгоритм **HS256**, передаётся как есть после `Bearer `.
- Неверный/просроченный/отсутствующий токен → **401** (см. §3).

### JWT payload (для справки; клиенту парсить не обязательно)
`{ sub: "<id>", email, role: "<code>", workshop_id: int|null, iat, exp }`
Выдаёт `create_access_token` (`app/core/security.py`).

### Время жизни
- `JWT_TTL_MINUTES` (по умолчанию **480 мин**) → в ответе `expiresIn` в **секундах**
  (`480 * 60 = 28800`). Проверено: `expiresIn = 28800`.
- Обновления токена (refresh) **нет**. Продление — только повторный `POST /api/auth/login`.

### Регистрация
- `POST /api/auth/register` — без токена; роль всегда **`crew_member`**,
  учётная запись активна; возвращает `UserMe` (токен **не** выдаётся — после
  регистрации нужен обычный `/login`).
- Дубль email/телефона → 409; неверный формат email/телефона/короткий пароль → 400.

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
  (у `VALIDATION_ERROR` — объект с полями ошибки; у `CONFLICT` перехода
  статуса заявки — `{fromStatus,toStatus,allowed}`; у `429` — `{retryAfter}`).
- `GET /api/reports/download/{token}` при успехе отдаёт **не** конверт, а сам
  файл (`FileResponse`); ошибки — в конверте.
- `GET /api/dashboard/events` отдаёт **SSE-поток**, не конверт.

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
встречаются в `app/core/errors.py`, `ratelimit.py`, `rbac.py`, `security.py`,
роутерах, сервисах отчётов и триггерах БД:

| HTTP | `error_code` | Когда | `data` |
|---:|---|---|---|
| 400 | `VALIDATION_ERROR` | не пройдена валидация тела/query/path; бизнес-валидация: недопустимый `status`/`priority`/`orderType` в фильтре, аварийная заявка без `failureReason`, `quantity ≤ 0` в поступлении, несуществующий `crewId`/`role`/`workshopId`, `dateTo < dateFrom`, дата выполнения для «Выполнено», неизвестный `reportType`, период отчёта > 5 лет | `{field, errors:[{field,message}]}` |
| 401 | `UNAUTHORIZED` | нет токена / пользователь из токена не найден | `null` |
| 401 | `INVALID_CREDENTIALS` | неверный email/пароль при логине | `null` |
| 401 | `TOKEN_EXPIRED` | срок JWT истёк | `null` |
| 401 | `INVALID_TOKEN` | токен битый / нет `sub` / неверная подпись | `null` |
| 403 | `FORBIDDEN` | роль не та; мастер чужого цеха; у мастера нет цеха; `crew_member` на заявке, не назначенной ему или его бригаде (`start`/`complete`) | `null` |
| 403 | `USER_DISABLED` | `is_active=false` | `null` |
| 404 | `NOT_FOUND` | объект по id не найден: оборудование, вид ТО, материал, бригада, пользователь, запись графика, заявка, заявка по номеру, **неизвестный токен отчёта** | `null` |
| 404 | `HTTP_404` | роут не найден (fallback Starlette) | `null` |
| 405 | `HTTP_405` | метод не поддерживается на пути | `null` |
| 409 | `CONFLICT` | UNIQUE/FK/CHECK БД; бизнес-конфликты (см. ниже); **дубль email/телефона при регистрации** | `null` (у перехода статуса заявки — `{fromStatus,toStatus}`; у недопустимого перехода добавляется `allowed`) |
| 410 | `REPORT_EXPIRED` | истёк `REPORT_TTL_SECONDS` ссылки отчёта или файл недоступен — сформируйте заново; известный просроченный токен остаётся 410 и после уборки | `null` |
| 429 | `RATE_LIMIT_EXCEEDED` | превышен лимит `RATE_LIMIT_PER_MINUTE` (заголовок `Retry-After` — секунды до сброса окна) | `{retryAfter: int}` |
| 500 | `INTERNAL_ERROR` | непредвиденная ошибка (без стектрейса клиенту) | `null` |
| 500 | `CONFIGURATION_ERROR` | редкий случай: в справочнике нет роли `crew_member` при регистрации | `null` |

**409 `CONFLICT` реально возникает на:**
- дубль `inventoryNumber` / `code` вида ТО / `sku` материала / `code` бригады / `email`/`phone` пользователя (в т.ч. при регистрации);
- удаление с зависимостями: оборудование с заявками/графиком, вид ТО с графиком/заявками, материал с списаниями, бригада с заявками;
- деактивация вида ТО при активном графике; деактивация бригады при назначенных заявках;
- дубль слота в графике, повторная `plan` из одной записи;
- удаление записи графика, из которой создана заявка; перепланирование выполненной записи;
- переход статуса заявки вне матрицы; отмена после фактического начала; завершение/закрытие не из положенного статуса;
- `PATCH /status` в «Выполнена» (нужен `POST /complete` с отчётом и списанием), в «Назначена» без `crewId`, в «Закрыта» без `actualEnd`/`completionReport`;
- недостаток материала при списании; пересечение интервалов бригады;
- деактивация собственной учётной записи;
- **`DELETE /api/users/{id}` — всегда 409** (физическое удаление запрещено).

**Rate limit (`429`)** — middleware, поэтому может прийти на **любой** путь,
кроме исключённых: `/api/health`, `/api/dashboard/events`, `/api/openapi.json`,
`/api/docs`, `/favicon.ico` и всех `OPTIONS` (CORS preflight). Клиент
определяется по `Authorization` (хэш токена), иначе по IP (`X-Forwarded-For`,
затем адрес сокета).

> Fallback для любых `StarletteHTTPException`: `error_code = "HTTP_<status>"`
> (например `HTTP_404`, `HTTP_405`).

### Примеры тел (реальные ответы)

**400 VALIDATION_ERROR** (неизвестный тип отчёта):
```json
{"success":false,"data":null,"message":"Поле 'reportType': неизвестный тип отчёта. Допустимые: workshop-summary, downtime, work-orders, materials","error_code":"VALIDATION_ERROR"}
```

**400 VALIDATION_ERROR** (аварийная заявка без причины):
```json
{"success":false,"data":null,"message":"Поле 'failureReason': для аварийной заявки обязательно указывается причина отказа","error_code":"VALIDATION_ERROR"}
```

**401 INVALID_CREDENTIALS** (логин):
```json
{"success":false,"data":null,"message":"Неверный email или пароль","error_code":"INVALID_CREDENTIALS"}
```

**409 CONFLICT** (недопустимый переход статуса заявки):
```json
{"success":false,"data":{"fromStatus":"Создана","toStatus":"Выполнена","allowed":["Назначена","Отменена"]},"message":"Переход «Создана» → «Выполнена» недопустим. Допустимые: Назначена, Отменена","error_code":"CONFLICT"}
```

**404 NOT_FOUND** (неизвестный токен отчёта):
```json
{"success":false,"data":null,"message":"Ссылка на отчёт недействительна или файл уже удалён","error_code":"NOT_FOUND"}
```

**410 REPORT_EXPIRED** (ссылка отчёта просрочена):
```json
{"success":false,"data":null,"message":"Срок действия ссылки истёк (TTL 15 с). Сформируйте отчёт заново","error_code":"REPORT_EXPIRED"}
```

**429 RATE_LIMIT_EXCEEDED** (с заголовком `Retry-After: 60`):
```json
{"success":false,"data":{"retryAfter":60},"message":"Слишком много запросов: не более 120 в минуту. Повторите через 60 с","error_code":"RATE_LIMIT_EXCEEDED"}
```

> Обработка 400 в клиентах: подсветить поля из `data.errors[].field` и показать
> `data.errors[].message`. При `429` — подождать `Retry-After` (или
> `data.retryAfter`) секунд и повторить; в UI — мягкое уведомление.

---

## 4. Таблица эндпоинтов (реально работающие)

Всего **71 операция** на **51 пути** (снято из живого `openapi.json`).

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
| 3 | POST | `/api/auth/register` | саморегистрация (`crew_member`) | — | **201** `Envelope<UserMe>` | 400, 409, 500 `CONFIGURATION_ERROR` | готово |
| 4 | GET | `/api/auth/me` | профиль текущего | any | 200 `Envelope<UserMe>` | 401, 403 `USER_DISABLED` | готово |

### 4.2 Оборудование и виды ТО

| # | Метод | Путь | Назначение | Роль | Успех | Ошибки | Статус |
|--:|---|---|---|---|---|---|:--:|
| 5 | GET | `/api/equipment` | список + фильтры + пагинация | any; `master@ws` | 200 `Envelope<Page<EquipmentShort>>` | 400, 401, 403 | готово |
| 6 | GET | `/api/equipment/select` | краткий список `{id,label}` | any; `master@ws` | 200 `Envelope<SelectItem[]>` | 401, 403 | готово |
| 7 | GET | `/api/equipment/{id}` | карточка + история + заявки | any; `master@ws` | 200 `Envelope<EquipmentDetail>` | 401, 403, 404 | готово |
| 8 | POST | `/api/equipment` | создание оборудования | admin/engineer/master (`master@ws`) | **201** `Envelope<EquipmentDetail>` | 400, 401, 403, 409 | готово |
| 9 | PUT | `/api/equipment/{id}` | частичное обновление | admin/engineer/master (`master@ws`) | 200 `Envelope<EquipmentDetail>` | 400, 401, 403, 404, 409 | готово |
| 10 | DELETE | `/api/equipment/{id}` | удаление | admin/engineer/master (`master@ws`) | 200 `Envelope<null>` | 401, 403, 404, 409 | готово |
| 11 | PATCH | `/api/equipment/{id}/status` | смена статуса | admin/engineer/master (`master@ws`) | 200 `Envelope<EquipmentDetail>` | 400, 401, 403, 404, 409 | готово |
| 12 | GET | `/api/maintenance-types` | справочник видов ТО | any | 200 `Envelope<MaintenanceTypeOut[]>` | 401 | готово |
| 13 | POST | `/api/maintenance-types` | создание вида ТО | admin/engineer | **201** `Envelope<MaintenanceTypeOut>` | 400, 401, 403, 409 | готово |
| 14 | PUT | `/api/maintenance-types/{id}` | изменение | admin/engineer | 200 `Envelope<MaintenanceTypeOut>` | 400, 401, 403, 404, 409 | готово |
| 15 | DELETE | `/api/maintenance-types/{id}` | удаление | admin/engineer | 200 `Envelope<null>` | 401, 403, 404, 409 | готово |

### 4.3 Справочники: цеха, роли, материалы, бригады, пользователи

| # | Метод | Путь | Назначение | Роль | Успех | Ошибки | Статус |
|--:|---|---|---|---|---|---|:--:|
| 16 | GET | `/api/workshops` | справочник цехов | any | 200 `Envelope<WorkshopOut[]>` | 401 | готово |
| 17 | GET | `/api/roles` | справочник ролей | any | 200 `Envelope<RoleOut[]>` | 401 | готово |
| 18 | GET | `/api/materials` | материалы + фильтры + пагинация | any | 200 `Envelope<Page<MaterialOut>>` | 400, 401 | готово |
| 19 | GET | `/api/materials/select` | краткий список `{id,label}` | any | 200 `Envelope<SelectItem[]>` | 401 | готово |
| 20 | GET | `/api/materials/shortages` | дефицит (`stock ≤ minStock`) | any | 200 `Envelope<MaterialShortageOut[]>` | 401 | готово |
| 21 | GET | `/api/materials/{id}` | карточка материала | any | 200 `Envelope<MaterialOut>` | 401, 404 | готово |
| 22 | POST | `/api/materials` | создание материала | admin/engineer | **201** `Envelope<MaterialOut>` | 400, 401, 403, 409 | готово |
| 23 | PUT | `/api/materials/{id}` | изменение (не остаток) | admin/engineer | 200 `Envelope<MaterialOut>` | 400, 401, 403, 404 | готово |
| 24 | DELETE | `/api/materials/{id}` | удаление | admin/engineer | 200 `Envelope<null>` | 401, 403, 404, 409 | готово |
| 25 | POST | `/api/materials/{id}/receipt` | приход на склад | admin/engineer | 200 `Envelope<MaterialOut>` | 400 (`quantity≤0`), 401, 403, 404 | готово |
| 26 | GET | `/api/crews` | бригады + фильтры + пагинация | any; `master@ws` | 200 `Envelope<Page<CrewShortOut>>` | 400, 401, 403 | готово |
| 27 | GET | `/api/crews/select` | краткий список | any; `master@ws` | 200 `Envelope<SelectItem[]>` | 401, 403 | готово |
| 28 | GET | `/api/crews/{id}` | карточка бригады (состав, загрузка) | any; `master@ws` | 200 `Envelope<CrewDetail>` | 401, 403, 404 | готово |
| 29 | POST | `/api/crews` | создание бригады | admin | **201** `Envelope<CrewDetail>` | 400, 401, 403, 409 | готово |
| 30 | PUT | `/api/crews/{id}` | изменение / деактивация | admin | 200 `Envelope<CrewDetail>` | 400, 401, 403, 404, 409 | готово |
| 31 | DELETE | `/api/crews/{id}` | удаление | admin | 200 `Envelope<null>` | 401, 403, 404, 409 | готово |
| 32 | POST | `/api/crews/{id}/members` | добавить члена (`{userId}`) | admin | 200 `Envelope<CrewMemberOut[]>` | 400, 401, 403, 404, 409 | готово |
| 33 | POST | `/api/crews/{id}/members/{userId}` | добавить члена (в пути) | admin | 200 `Envelope<CrewMemberOut[]>` | 401, 403, 404, 409 | готово |
| 34 | DELETE | `/api/crews/{id}/members/{userId}` | убрать члена | admin | 200 `Envelope<CrewMemberOut[]>` | 401, 403, 404 | готово |
| 35 | GET | `/api/users` | пользователи + фильтры | admin | 200 `Envelope<Page<UserOut>>` | 400, 401, 403 | готово |
| 36 | GET | `/api/users/select` | краткий список | any | 200 `Envelope<SelectItem[]>` | 401 | готово |
| 37 | GET | `/api/users/{id}` | карточка | admin | 200 `Envelope<UserOut>` | 401, 403, 404 | готово |
| 38 | POST | `/api/users` | создание | admin | **201** `Envelope<UserOut>` | 400, 401, 403, 409 | готово |
| 39 | PUT | `/api/users/{id}` | изменение | admin | 200 `Envelope<UserOut>` | 400, 401, 403, 404, 409 | готово |
| 40 | PATCH | `/api/users/{id}/active` | деактивация/активация | admin | 200 `Envelope<UserOut>` | 400, 401, 403, 404, 409 | готово |
| 41 | DELETE | `/api/users/{id}` | **запрещено** (всегда 409) | admin | — | **409** `CONFLICT` | готово |

> `DELETE /api/users/{id}` в схеме объявлен с `status_code=409`: физическое
> удаление запрещено, использовать `PATCH /api/users/{id}/active`.

### 4.4 График ТО

| # | Метод | Путь | Назначение | Роль | Успех | Ошибки | Статус |
|--:|---|---|---|---|---|---|:--:|
| 42 | GET | `/api/maintenance-schedule` | список + фильтры + пагинация | any; `master@ws` | 200 `Envelope<Page<ScheduleOut>>` | 400, 401, 403 | готово |
| 43 | GET | `/api/maintenance-schedule/upcoming` | ближайшие N дней | any; `master@ws` | 200 `Envelope<ScheduleOut[]>` | 401, 403 | готово |
| 44 | GET | `/api/maintenance-schedule/overdue` | просроченные | any; `master@ws` | 200 `Envelope<ScheduleOut[]>` | 401, 403 | готово |
| 45 | GET | `/api/maintenance-schedule/{id}` | карточка записи | any; `master@ws` | 200 `Envelope<ScheduleOut>` | 401, 403, 404 | готово |
| 46 | POST | `/api/maintenance-schedule` | создание записи | admin/engineer/master (`master@ws`) | **201** `Envelope<ScheduleOut>` | 400, 401, 403, 409 (дубль слота) | готово |
| 47 | PUT | `/api/maintenance-schedule/{id}` | изменение | admin/engineer/master (`master@ws`) | 200 `Envelope<ScheduleOut>` | 400, 401, 403, 404, 409 (выполненная) | готово |
| 48 | DELETE | `/api/maintenance-schedule/{id}` | удаление | admin/engineer/master (`master@ws`) | 200 `Envelope<null>` | 401, 403, 404, 409 (создана заявка) | готово |
| 49 | PATCH | `/api/maintenance-schedule/{id}/status` | смена статуса | admin/engineer/master (`master@ws`) | 200 `Envelope<ScheduleOut>` | 400 («Выполнено» без `completedDate`), 401, 403, 404 | готово |
| 50 | POST | `/api/maintenance-schedule/{id}/plan` | создать заявку из записи | admin/engineer/master (`master@ws`) | **201** `Envelope<WorkOrderDetail>` | 401, 403, 404, 409 (повтор / «Выполнено»/«Отменено») | готово |

### 4.5 Заявки

| # | Метод | Путь | Назначение | Роль | Успех | Ошибки | Статус |
|--:|---|---|---|---|---|---|:--:|
| 51 | GET | `/api/work-orders` | список + фильтры + сортировка + пагинация | any; `master@ws` | 200 `Envelope<Page<WorkOrderListOut>>` | 400, 401, 403 | готово |
| 52 | GET | `/api/work-orders/select` | краткий список | any | 200 `Envelope<SelectItem[]>` | 401 | готово |
| 53 | GET | `/api/work-orders/by-number/{number}` | по номеру `Z-ГГГГ-NNNN` | any; `master@ws` | 200 `Envelope<WorkOrderDetail>` | 401, 403, 404 | готово |
| 54 | GET | `/api/work-orders/{id}` | карточка + материалы + таймлайн | any; `master@ws` | 200 `Envelope<WorkOrderDetail>` | 401, 403, 404 | готово |
| 55 | POST | `/api/work-orders` | создание (автономер) | admin/engineer/master (`master@ws`) | **201** `Envelope<WorkOrderDetail>` | 400 (аварийная без причины), 401, 403, 409 | готово |
| 56 | PUT | `/api/work-orders/{id}` | изменение (не терминальная) | admin/engineer/master (`master@ws`) | 200 `Envelope<WorkOrderDetail>` | 400, 401, 403, 404, 409 | готово |
| 57 | PATCH | `/api/work-orders/{id}/status` | переход по матрице без обхода бизнес-операций | admin/engineer/master (`master@ws`) | 200 `Envelope<WorkOrderDetail>` | 400, 401, 403, 404, 409 (недопустимый переход; «Выполнена» — только `/complete`; «Назначена» без бригады; «Закрыта» без отчёта/дат) | готово |
| 58 | POST | `/api/work-orders/{id}/crew` | назначить бригаду | admin/engineer/master (`master@ws`) | 200 `Envelope<WorkOrderDetail>` | 400 (`crewId`), 401, 403, 404, 409 (пересечение/неактивна) | готово |
| 59 | POST | `/api/work-orders/{id}/start` | старт работ | admin/engineer/master (`master@ws`) или `crew_member`-исполнитель | 200 `Envelope<WorkOrderDetail>` | 401, **403** (не назначена), 404, 409 | готово |
| 60 | POST | `/api/work-orders/{id}/complete` | завершение + списание | admin/engineer/master (`master@ws`) или `crew_member`-исполнитель | 200 `Envelope<WorkOrderDetail>` | 400 (даты/материал), 401, **403** (не назначена), 404, 409 (недостаток) | готово |
| 61 | POST | `/api/work-orders/{id}/close` | закрытие (те же проверки, что PATCH→«Закрыта») | **admin/master** (`master@ws`) | 200 `Envelope<WorkOrderDetail>` | 401, 403, 404, 409 (не «Выполнена»/нет отчёта/дат) | готово |
| 62 | GET | `/api/work-orders/{id}/materials` | списания материалов | any; `master@ws` | 200 `Envelope<WorkOrderMaterialOut[]>` | 401, 403, 404 | готово |
| 63 | GET | `/api/work-orders/{id}/cost` | стоимость материалов | any; `master@ws` | 200 `Envelope<WorkOrderCost>` | 401, 403, 404 | готово |

> **RBAC `crew_member` на заявках.** `POST /start` и `POST /complete` доступны
> `crew_member` только если заявка назначена лично ему (`assignedTo`) или он
> входит в бригаду `crewId`; иначе **403** «Заявка не назначена вам или вашей
> бригаде…». Остальные изменяющие операции с заявками для `crew_member` закрыты.
>
> **`PATCH /status` не обходит операции.** «В работе» выставляет `actualStart`
> (как `/start`), «Назначена» требует уже выбранную бригаду и проверки
> `/crew`, «Выполнена» запрещена — нужен `POST /complete` с отчётом и списанием,
> «Закрыта» выполняет проверки `/close` (`actualStart`, `actualEnd`,
> `completionReport`).

### 4.6 Аналитика и дашборд

| # | Метод | Путь | Назначение | Роль | Успех | Ошибки | Статус |
|--:|---|---|---|---|---|---|:--:|
| 64 | GET | `/api/dashboard/summary` | KPI + срезы | any; `master@ws` | 200 `Envelope<DashboardSummary>` | 400 (даты), 401, 403 | готово |
| 65 | GET | `/api/analytics` | распределения + тренд | any; `master@ws` | 200 `Envelope<AnalyticsReport>` | 400 (даты/period), 401, 403 | готово |
| 66 | GET | `/api/analytics/downtime` | динамика простоев + топ-5 | any; `master@ws` | 200 `Envelope<DowntimeReport>` | 400, 401, 403 | готово |
| 67 | GET | `/api/analytics/crews` | рейтинг бригад | any | 200 `Envelope<CrewRatingReport>` | 400, 401, 403 | готово |

### 4.7 Отчёты и реал-тайм

| # | Метод | Путь | Назначение | Роль | Успех | Ошибки | Статус |
|--:|---|---|---|---|---|---|:--:|
| 68 | GET | `/api/reports` | каталог типов отчётов | any | 200 `Envelope<ReportTypeOut[]>` | 401 | готово |
| 69 | POST | `/api/reports/export` | сформировать отчёт, вернуть ссылку | any; `master@ws` | 200 `Envelope<ReportLinkOut>` | 400 (тип/период/цех), 401, 403 | готово |
| 70 | GET | `/api/reports/download/{token}` | скачать файл по временной ссылке | **—** (токен = право доступа) | 200 файл (`FileResponse`) | 404 (никогда не выданный токен), 410 (TTL истёк; известный токен — в т.ч. после cleanup) | готово |
| 71 | GET | `/api/dashboard/events` | SSE-поток событий в scope цеха | any (Bearer или `?token=`) | 200 `text/event-stream` | 401, 403 (мастер без цеха / disabled) | готово |

> **`POST /api/reports/export` синхронный**: файл генерируется в рамках запроса,
> ответ — всегда `200` с `url`/`token`/`expiresAt`; `410` в схеме экспорта
> объявлен для полноты, фактически возникает только при скачивании.

### 4.8 Детали параметров запросов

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

**GET `/api/reports/download/{token}`**: `token` — path, `minLength 8`,
`maxLength 64`. Без авторизации: токен сам по себе является правом доступа.

**GET `/api/dashboard/events`**: `token` (str|null, `maxLength 4096`) — JWT для
браузерного `EventSource`; альтернатива — заголовок `Authorization: Bearer`
(приоритетнее). Query-токен проходит ту же проверку подписи/срока/активности.
Поток фильтруется по цеху пользователя (см. §5.19). Заголовки ответа:
`Cache-Control: no-cache`, `Connection: keep-alive`, `X-Accel-Buffering: no`.
Поток исключён из rate limit.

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
> Регистрация — отдельная схема `RegisterRequest`, см. §5.17.

### 5.3 `TokenResponse`
| Поле | Тип | Обяз. |
|---|---|:--:|
| `accessToken` | str | * |
| `tokenType` | str | (default `"bearer"`) |
| `expiresIn` | int | * |
| `user` | `UserMe` | * |

### 5.4 `UserMe` (профиль; `/auth/me`, `/auth/register`, `user` в `TokenResponse`)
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

`PATCH /status` подчиняется тем же правилам, а не только матрице:
- `→ «В работе»` выполняет `start_work`: выставляет `actualStart`, если он ещё `null`;
- `→ «Назначена»` требует уже заданный `crewId` и проходит проверки `assign_crew` (активность, пересечение);
- `→ «Выполнена»` запрещён (409): только `POST /complete` с `completionReport` и списанием материалов;
- `→ «Закрыта»` выполняет `close_work`: требует `actualStart`, `actualEnd` и непустой `completionReport`;
- `→ «Отменена»` запрещён после фактического начала работ.

`POST /start` и `POST /complete` для `crew_member` разрешены только исполнителю:
`assignedTo == user.id` или пользователь входит в назначенную бригаду `crewId`.
Иначе **403 `FORBIDDEN`**; прочие изменяющие операции с заявками для
`crew_member` закрыты (чтение карточки/списка — по общим правилам `any`).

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
Простой в `timeline` и `topEquipment` — пересечение фактического интервала с
границами периода, а не полная длительность заявки.

`CrewRatingReport`: `periodFrom`, `periodTo`,
`crews: CrewEfficiency[]` (`crewId*`, `code*`, `name*`, `assigned*`, `completed*`,
`inTime*`, `averageCompletionHours*`, `totalDowntimeHours*`,
`totalMaterialCost*`, `rating*`).

### 5.17 `RegisterRequest` (тело `POST /api/auth/register`)
| Поле | Тип | Обяз. | Ограничения |
|---|---|:--:|---|
| `email` | str | * | 5..120, формат `name@domain.tld` |
| `phone` | str | * | формат `+7XXXXXXXXXX` (`^\+7\d{10}$`) |
| `lastName` | str | * | 1..60 |
| `firstName` | str | * | 1..60 |
| `middleName` | str\|null | | ≤60 |
| `password` | str | * | 6..200 |
| `workshopId` | int\|null | | `>0` |

Роль всегда `crew_member`, `isActive=true`. Ответ — `201 Envelope<UserMe>`.

### 5.18 Отчёты
`ReportParamOut`: `name:str*`, `type:str*` (`string`\|`date`\|`integer`),
`required:bool` (default false), `description:str|null`.

`ReportTypeOut`: `code:str*`, `title:str*`, `description:str*`,
`format:str*` (`pdf`\|`xlsx`), `contentType:str*`, `params: ReportParamOut[]`.

Каталог типов (реальный ответ `GET /api/reports`):

| `code` | `title` | `format` | `contentType` |
|---|---|---|---|
| `workshop-summary` | Сводка по цеху | `pdf` | `application/pdf` |
| `downtime` | Простои оборудования | `pdf` | `application/pdf` |
| `work-orders` | Реестр заявок | `xlsx` | `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` |
| `materials` | Расход материалов | `xlsx` | то же |

У всех типов параметры: `dateFrom` (date*, начало), `dateTo` (date*, окончание),
`workshopId` (integer, необязателен; мастеру подставляется его цех).

`ReportExportParams`: `dateFrom:date*`, `dateTo:date*`, `workshopId:int|null`.
`ReportExportRequest`: `reportType:str*`, `params:ReportExportParams*`.

Период трактуется исторически: «Просрочено» и «Открыто на конец периода» в
`workshop-summary` считаются на `dateTo` (не на `CURRENT_DATE`), с учётом
`actualEnd` и отмены до конца периода; простой в `downtime` обрезается
границами периода.

`ReportLinkOut`:
| Поле | Тип | Обяз. | Прим. |
|---|---|:--:|---|
| `url` | str | * | относительный путь `/api/reports/download/{token}` |
| `token` | str | * | 32-символьный hex (UUID) |
| `expiresAt` | datetime | * | момент истечения (UTC) |
| `fileName` | str | * | напр. `workshop-summary_2026-01-01_2026-12-01.pdf` |
| `contentType` | str | * | MIME файла |
| `sizeBytes` | int | (default 0) | размер файла |
| `ttlSeconds` | int | * | время жизни ссылки (15 по умолчанию) |

TTL начинается после записи файла отчёта, а не после начала рендера.
`GET /api/reports/download/{token}` отдаёт **404** только для токена, который
сервис никогда не выдавал; известный просроченный токен — **410**, в том числе
после `cleanup_expired`. Уборка удаляет только собственные файлы отчётов с
именем `<uuid>.pdf` / `<uuid>.xlsx`, не затрагивая прочие файлы каталога.

### 5.19 SSE: формат кадров и события
Поток `text/event-stream`. Первый кадр — комментарий `: connected`. Каждые
`SSE_HEARTBEAT_SECONDS` (15 с) — `event: ping`. Полезные события — с полем
`event:` и одной строкой `data:` (JSON):

```
: connected

event: ping
data: {"timestamp":"2026-12-01T00:00:00+00:00"}

event: work_order.created
data: {"event":"work_order.created","timestamp":"...","data":{...}}
```

Общая обёртка `data` любого события: `{ event: str, timestamp: ISO8601, data: {…} }`.
Поля `data.data` по типам:

| Событие | Поля `data.data` |
|---|---|
| `work_order.created` | `id`, `number`, `status`, `orderType`, `priority`, `equipmentId`, `workshopId` |
| `work_order.status_changed` | `id`, `number`, `status`, `fromStatus`, `equipmentId`, `workshopId`, `crewId` |
| `equipment.status_changed` | `id`, `inventoryNumber`, `name`, `status`, `workshopId` |
| `schedule.updated` | `id`, `action`, `equipmentId`, `workshopId`, `maintenanceTypeId`, `plannedDate`, `status` |
| `material.low_stock` | `materialId`, `sku`, `name`, `stock`, `minStock` |

Поток фильтруется по scope пользователя: событие с `workshopId` доставляется
только подписчикам этого цеха. `admin`/`manager`/`engineer` видят все цеха;
`master` — только свой (`workshopId` обязателен, иначе 403); `crew_member` —
свой цех и цеха своих бригад. События без `workshopId` (например,
`material.low_stock`) считаются общими.

Клиент: при получении события инвалидирует соответствующий кэш/список.
Переподключение — `1 → 2 → 5 → 10 → 30 с`; токен в `?token=` (EventSource не
умеет заголовки), при истечении JWT — переоткрытие с новым токеном. Query-токен
проходит ту же проверку, что и `Authorization: Bearer`; заголовок приоритетнее.

---

## 6. Что осталось

Функциональные пункты P0/P1 **закрыты** (отчёты, SSE, rate limit, регистрация
реализованы). Остались только P2-документация и ограничения реализации.

### 6.1 Документация — ПЛАНИРУЕТСЯ (P2)
- `docs/api/openapi.json` — **добавлен** (актуальная схема, 51 путь / 71 операция).
- `docs/api/README.md` — **отсутствует**, хотя `README.md` на него ссылается:
  нужна краткая внешняя документация (curl-примеры, сценарии, схемы потоков).

### 6.2 Ограничения реализации (не пробелы функционала)
- **Один воркер.** Хранилище токенов отчётов, файлы (`api/var/reports`), лимитер
  и SSE-брокер — в памяти/на диске **одного процесса**. При запуске с несколькими
  воркерами (`--workers N`): ссылка на отчёт, выданная одним воркером, может не
  найтись на другом (404); rate limit считается отдельно на воркер; SSE-события
  доставляются только подписчикам того же воркера. Для кластера нужен общий
  storage (Redis/NFS) — P2.
- **Отчёты.** Генерация синхронная (`POST /export` → 200); TTL стартует после
  записи файла; файлы чистятся при следующем экспорте и по TTL при скачивании;
  известный просроченный токен отвечает 410 и после уборки; уборка затрагивает
  только `<uuid>.pdf|xlsx`; `url` относительный — клиент добавляет базовый адрес.
- **Rate limit** — middleware, поэтому **не отражён в `openapi.json`**; состояние
  в памяти на процесс; ключ — хэш Bearer-токена, иначе IP (`X-Forwarded-For`).
- **SSE** — события не персистятся (нет истории/`Last-Event-ID`); медленный
  клиент теряет старые кадры (очередь на 200 сообщений); поток ограничен
  цехами пользователя (см. §5.19); токен в `?token=` валидируется так же, как
  Bearer, но может попадать в логи прокси — учитывать при эксплуатации.
- **`410` у экспорта** объявлен в схеме для полноты, но фактически возникает
  только на `GET /reports/download/{token}`.

### 6.3 Закрытые вопросы прежних редакций
- Отчёты PDF/XLSX + временная ссылка — **реализованы** (`/api/reports*`).
- SSE `/api/dashboard/events` — **реализован** (события + ping).
- Rate limit `429` + `Retry-After` — **реализован** (middleware).
- `POST /api/auth/register` — **реализован** (роль `crew_member`).
- `*/select`, `/workshops`, `/roles`, сортировка заявок, `int`-идентификаторы — закрыты ранее.

---

## 7. Карта: экраны клиентов → эндпоинты

### 7.1 Desktop (PySide6) — экраны из `PLAN.md` Phase 4

| Экран | Нужные эндпоинты | Сейчас есть | Чего не хватает |
|---|---|---|---|
| **Авторизация** | `POST /api/auth/login`, `GET /api/auth/me` | ✅ | — (refresh не нужен, локальное хранение токена) |
| **Дашборд** | `GET /api/dashboard/summary`, `GET /api/dashboard/events` | ✅ | — |
| **Оборудование** | `/api/equipment*` (+`/select`, `/status`), `GET /api/maintenance-types`, `GET /api/workshops` | ✅ | — |
| **График ТО** | `/api/maintenance-schedule*` (`/upcoming`, `/overdue`, `/{id}/plan`, `/{id}/status`), `GET /api/maintenance-types`, `GET /api/crews` | ✅ | — |
| **Заявки** | `/api/work-orders*` (список, карточка, create, `/{id}/status`, `/crew`, `/start`, `/complete`, `/close`, `/materials`, `/cost`, `/by-number`) | ✅ | — |
| **Материалы** | `/api/materials*`, `/shortages`, `/{id}/receipt`, `/select` | ✅ | — |
| **Бригады** | `/api/crews*`, `/members`, `/select` | ✅ | — |
| **Отчёты** | `GET /api/reports`, `POST /api/reports/export`, `GET /api/reports/download/{token}` | ✅ | — |
| **Уведомления** | SSE `GET /api/dashboard/events` | ✅ | — (либо poll `/dashboard/summary`) |
| **Настройки** | `GET /api/auth/me`, `/api/users*` (+ `/active`), `POST /api/auth/register` | ✅ | — |

### 7.2 Web (React + TS) — экраны из `PLAN.md` Phase 5

| Экран | Нужные эндпоинты | Сейчас есть | Чего не хватает |
|---|---|---|---|
| **Логин / регистрация** | `POST /api/auth/login`, `POST /api/auth/register`, `GET /api/auth/me` | ✅ | — |
| **Дашборд** | `GET /api/dashboard/summary`, `GET /api/dashboard/events` (SSE) | ✅ | — |
| **Аналитика** | `GET /api/analytics`, `/analytics/downtime`, `/analytics/crews` | ✅ | экспорт PNG/CSV — клиентская задача |
| **Заявки** | `/api/work-orders*` | ✅ | — |
| **Оборудование** | `/api/equipment*`, `/api/maintenance-types`, `/api/workshops` | ✅ | — |
| **График ТО** | `/api/maintenance-schedule*` | ✅ | — |
| **Справочники** | `/api/maintenance-types`, `/api/materials*`, `/api/crews*`, `/api/workshops`, `/api/roles`, `/api/users*` | ✅ | — |
| **Отчёты** | `/api/reports*` | ✅ | — |
| **Пользователи** | `/api/users*` (+ `/active`, `/select`) | ✅ | — |

---

## 8. Пробелы (что нужно клиентам, но API не отдаёт)

Функциональных пробелов P0/P1 нет. Остались P2-пункты и эксплуатационные
ограничения (см. §6).

| # | Пробел | Приоритет | Затрагивает | Комментарий |
|--:|---|---|---|---|
| 1 | **`docs/api/README.md`** — внешнее руководство (curl-примеры, сценарии) | **P2** | сдача/зачёт | `docs/api/openapi.json` уже есть; README ссылается на отсутствующий файл |
| 2 | **Мультиворкерная устойчивость** отчётов/лимитера/SSE | **P2** | прод-развёртывание | общий storage (Redis/NFS) для токенов/файлов/счётчиков/событий |
| 3 | **Сортировка `/api/equipment`** по произвольным полям | **P2** | UI колонок оборудования | сейчас только по `inventoryNumber` |
| 4 | **История SSE** (`Last-Event-ID`, буфер событий) | **P2** | переподключение уведомлений | сейчас события без персистенции |

Мелкие замечания контракта:
- `410` для отчётов реализован как `REPORT_EXPIRED`; в старом референсе был
  заявлен `404` — итоговая семантика: **404 — никогда не выданный токен,
  410 — истёк TTL**, в том числе после `cleanup_expired`; уборка удаляет только
  UUID-файлы отчётов.
- Исторические агрегаты отчётов считаются на `dateTo`, а не на `CURRENT_DATE`;
  `crew_member` допускается к `/start` и `/complete` только на назначенной
  заявке.
- Роль `crew` vs `crew_member` — фактический код в БД/коде **`crew_member`**.
