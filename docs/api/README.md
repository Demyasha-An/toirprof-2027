# ТОиР-Проф — руководство по REST API

Версия API: **0.1.0** · Milestone 3
Базовый адрес: `http://127.0.0.1:8000` · Swagger UI: `/api/docs` · OpenAPI: `/api/openapi.json`
Машиночитаемый контракт: [`openapi.json`](openapi.json) (снят с работающего приложения).

---

## 1. Аутентификация

1. `POST /api/auth/login` с `{ "email", "password" }` → JWT (HS256, TTL 8 часов).
2. Дальше каждый запрос — с заголовком:

```
Authorization: Bearer <accessToken>
```

Демо-учётные записи (пароль `toirprof`):

| Email | Роль | Область |
|---|---|---|
| `admin@pmz.ru` | admin | всё |
| `gromov@pmz.ru` | manager | чтение и отчёты |
| `belov@pmz.ru` | engineer | справочники, заявки, аналитика |
| `ivanov@pmz.ru` | master | только свой цех (МСЦ) |
| `kuznetsov@pmz.ru` | crew_member | свои заявки |

Роли: `admin`, `manager`, `engineer`, `master`, `crew_member`.
Нет токена/просрочен → **401**, роль не подходит или мастер чужого цеха → **403**.

Самостоятельная регистрация: `POST /api/auth/register` — роль всегда
`crew_member`, учётная запись активна; дубль email/телефона → **409**.

---

## 2. Формат ответа (envelope)

Любой ответ — объект:

```json
{
  "success": true,
  "data": { },
  "message": "OK",
  "error_code": null
}
```

Ошибка:

```json
{
  "success": false,
  "data": null,
  "message": "Поле 'dateTo': окончание периода раньше начала",
  "error_code": "VALIDATION_ERROR"
}
```

Исключение — бинарные ответы (`GET /api/reports/download/{token}`) и поток SSE.

### Коды

| Код | Когда | `error_code` |
|---|---|---|
| 200 | чтение/операция | — |
| 201 | создание (заявка, пользователь, регистрация) | — |
| 400 | валидация, в `data.field` — проблемное поле | `VALIDATION_ERROR` |
| 401 | нет/просрочен/неверен токен, неверный пароль | `UNAUTHORIZED`, `TOKEN_EXPIRED`, `INVALID_CREDENTIALS` |
| 403 | RBAC, чужой цех, деактивированный счёт | `FORBIDDEN`, `USER_DISABLED` |
| 404 | объект/токен не найден | `NOT_FOUND` |
| 409 | уникальность, FK, триггеры БД | `CONFLICT` |
| 410 | ссылка на отчёт истекла | `REPORT_EXPIRED` |
| 429 | превышен rate limit | `RATE_LIMIT_EXCEEDED` |
| 500 | внутренняя ошибка (без стектрейса) | `INTERNAL_ERROR` |

---

## 3. Rate limit

Не более `RATE_LIMIT_PER_MINUTE` запросов в минуту с одного клиента
(по умолчанию 120). Клиент определяется по токену, без токена — по IP.
Превышение → **429** с заголовком `Retry-After` (секунды до освобождения окна).

Не считаются: `GET /api/health`, SSE-поток, OpenAPI, CORS preflight.
Отключается переменной `RATE_LIMIT_ENABLED=false` (тесты работают с выключенным).

---

## 4. Отчёты

| Метод | Путь | Назначение |
|---|---|---|
| GET | `/api/reports` | каталог типов отчётов |
| POST | `/api/reports/export` | сформировать файл, вернуть временную ссылку |
| GET | `/api/reports/download/{token}` | скачать файл, пока живёт ссылка |

Типы: `workshop-summary` (PDF), `downtime` (PDF), `work-orders` (XLSX),
`materials` (XLSX). Параметры: `dateFrom`, `dateTo` (обязательны),
`workshopId` (необязателен; мастеру подставляется его цех).

Ответ экспорта:

```json
{
  "success": true,
  "data": {
    "url": "/api/reports/download/60782b8db4a04516b49b8e1057b70961",
    "token": "60782b8db4a04516b49b8e1057b70961",
    "expiresAt": "2026-12-01T00:30:15+00:00",
    "fileName": "workshop-summary_2026-01-01_2026-12-31.pdf",
    "contentType": "application/pdf",
    "sizeBytes": 50559,
    "ttlSeconds": 15
  },
  "message": "Отчёт сформирован: ссылка действует ограниченное время",
  "error_code": null
}
```

Ссылка живёт `REPORT_TTL_SECONDS` секунд (по умолчанию **15**). Файл лежит в
`api/var/reports/` под именем UUID. После истечения — **410 Gone**; неизвестный
токен — **404**. Ссылка самодостаточна: токен и есть право доступа.

---

## 5. SSE (реальные события)

`GET /api/dashboard/events?token=<JWT>` → `text/event-stream`.

События: `work_order.created`, `work_order.status_changed`,
`equipment.status_changed`, `schedule.updated`, `material.low_stock`.
Heartbeat — `event: ping` каждые 15 секунд. Авторизация: `?token=` (для
браузерного EventSource) или `Authorization: Bearer`.

```
: connected

event: work_order.created
data: {"event":"work_order.created","timestamp":"2026-12-01T00:15:00+00:00","data":{"id":15,"number":"Z-2027-0007","status":"Создана"}}
```

---

## 6. Примеры curl (10 ключевых сценариев)

Все примеры — из корня проекта, `jq` — только для читаемого вывода.

### 1. Проверка живости

```bash
curl -s http://127.0.0.1:8000/api/health
```

### 2. Вход и сохранение токена

```bash
TOKEN=$(curl -s -X POST http://127.0.0.1:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@pmz.ru","password":"toirprof"}' | jq -r .data.accessToken)
```

### 3. Профиль

```bash
curl -s http://127.0.0.1:8000/api/auth/me -H "Authorization: Bearer $TOKEN"
```

### 4. Регистрация

```bash
curl -s -X POST http://127.0.0.1:8000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"petrov@pmz.ru","phone":"+79001234567",
       "lastName":"Петров","firstName":"Пётр",
       "password":"secret123","workshopId":1}'
```

Повторный запрос с тем же email/телефоном → 409.

### 5. Оборудование: фильтры и поиск

```bash
curl -s "http://127.0.0.1:8000/api/equipment?workshopId=1&status=В%20работе&search=стан&page=1&pageSize=10" \
  -H "Authorization: Bearer $TOKEN"
```

### 6. Заявка: полный жизненный цикл

```bash
# создать
curl -s -X POST http://127.0.0.1:8000/api/work-orders \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"orderType":"Плановая","priority":"Средний","equipmentId":2,
       "title":"ТО станка","plannedStart":"2027-02-01","plannedEnd":"2027-02-03"}'

# назначить бригаду → начало → завершение со списанием → закрытие
curl -s -X POST http://127.0.0.1:8000/api/work-orders/15/crew \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"crewId":1}'
curl -s -X POST http://127.0.0.1:8000/api/work-orders/15/start -H "Authorization: Bearer $TOKEN"
curl -s -X POST http://127.0.0.1:8000/api/work-orders/15/complete \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"completionReport":"Готово","materials":[{"materialId":1,"quantity":2}]}'
curl -s -X POST http://127.0.0.1:8000/api/work-orders/15/close \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{}'
```

Недопустимый переход, занятая бригада, недостаток материала → 409 с номером
заявки и требуемым количеством.

### 7. График ТО → заявка

```bash
curl -s "http://127.0.0.1:8000/api/maintenance-schedule/upcoming?days=7" \
  -H "Authorization: Bearer $TOKEN"
curl -s -X POST http://127.0.0.1:8000/api/maintenance-schedule/4/plan \
  -H "Authorization: Bearer $TOKEN"
```

### 8. Аналитика и дашборд

```bash
curl -s "http://127.0.0.1:8000/api/dashboard/summary" -H "Authorization: Bearer $TOKEN"
curl -s "http://127.0.0.1:8000/api/analytics?dateFrom=2026-01-01&dateTo=2026-12-31&period=month" \
  -H "Authorization: Bearer $TOKEN"
curl -s "http://127.0.0.1:8000/api/analytics/downtime?period=week" -H "Authorization: Bearer $TOKEN"
curl -s "http://127.0.0.1:8000/api/analytics/crews" -H "Authorization: Bearer $TOKEN"
```

### 9. Отчёт: экспорт и скачивание (ссылка 15 с)

```bash
RESP=$(curl -s -X POST http://127.0.0.1:8000/api/reports/export \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"reportType":"workshop-summary","params":{"dateFrom":"2026-01-01","dateTo":"2026-12-31","workshopId":1}}')
URL=$(echo "$RESP" | jq -r .data.url)

curl -s -o report.pdf "http://127.0.0.1:8000$URL"      # 200, %PDF
sleep 16
curl -s "http://127.0.0.1:8000$URL"                    # 410 REPORT_EXPIRED
```

Типы: `workshop-summary`, `downtime` (PDF), `work-orders`, `materials` (XLSX).

### 10. SSE-поток

```bash
curl -N "http://127.0.0.1:8000/api/dashboard/events?token=$TOKEN"
```

В другом терминале создайте заявку — в потоке появится `work_order.created`;
раз в 15 с приходит `event: ping`.

---

## 7. Переменные окружения API

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://toirprof:toirprof@127.0.0.1:55433/toirprof` | подключение к БД |
| `JWT_SECRET` | dev-значение | подпись токена (обязательна в проде) |
| `JWT_TTL_MINUTES` | `480` | время жизни токена |
| `CORS_ORIGINS` | `http://localhost:5173,...` | источники Web |
| `REPORT_TTL_SECONDS` | `15` | жизнь ссылки на отчёт |
| `REPORT_DIR` | `api/var/reports` | каталог файлов отчётов |
| `SSE_HEARTBEAT_SECONDS` | `15` | период `event: ping` |
| `RATE_LIMIT_ENABLED` | `true` | включён ли rate limit |
| `RATE_LIMIT_PER_MINUTE` | `120` | запросов в минуту с клиента |
| `LOG_LEVEL` | `INFO` | уровень логирования |

---

## 8. Ограничения и замечания

- JSON — camelCase, БД — snake_case; даты — ISO 8601.
- Мастер (`master`) видит только свой цех; в отчётах `workshopId` подставляется
  принудительно, запрос чужого цеха → 403.
- Отчёты хранятся в памяти процесса (токен → файл). При нескольких воркерах
  Uvicorn ссылку нужно открывать на том же воркере, либо использовать файловое
  хранилище — для демонстрации достаточно одного процесса.
- `GET /api/reports/download/{token}` не требует токена: ссылка одноразовая и
  живёт 15 секунд.
