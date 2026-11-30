# ТОиР-Проф 2027

Полный программный комплекс для чемпионата «Профессионалы 2027», компетенция «Программные решения для бизнеса»: учёт технического обслуживания и ремонта оборудования АО «ПМЗ».

## Состав

| Каталог | Что внутри | Баллы |
|---|---|---:|
| `db/` | PostgreSQL: 14 таблиц, ограничения, триггеры, функции, seed, 54 проверки, ERD, словарь | А.4 + Б.1 |
| `api/` | FastAPI: JWT, RBAC, CRUD, жизненный цикл заявок, аналитика, отчёты, SSE | Б.2 |
| `desktop/` | PySide6: нативный клиент, сценарии заявок/ТО/материалов/бригад/отчётов | Б.3 |
| `web/` | React + TypeScript: SPA, дашборд, поиск, аналитика, отчёты, SSE | Б.4 |
| `docs/` | Диаграммы, API, руководства, презентационный сценарий | А.1–А.3 + Г |
| `desktop/tests/` | Приёмочная группа из пяти unit-тестов и регрессионные тесты клиента | В.1 |

Подробности — в [PLAN.md](PLAN.md).

## Быстрый старт (чистый клон)

Минимум: Docker Desktop, Python 3.11+ (API/desktop/диаграммы), Node.js 20+ (web).

### 1. Настройки и база данных

```powershell
Copy-Item .env.example .env
# при желании отредактируйте POSTGRES_PASSWORD и JWT_SECRET
powershell -ExecutionPolicy Bypass -File scripts/bootstrap.ps1
```

`bootstrap.ps1` — идемпотентный:

- создаёт `.env` из `.env.example`; плейсхолдеры `POSTGRES_PASSWORD`/`JWT_SECRET`
  заменяет случайными значениями (для уже существующей БД берёт пароль из контейнера);
- синхронизирует `db/.env` с корневым `.env` (его читает API);
- поднимает PostgreSQL через `docker compose --env-file .env -f db/compose.yaml up -d`;
- применяет `01_schema.sql` … `04_seed.sql` **только к пустой базе**, затем прогоняет
  `05_verify.sql`.

Ожидаемый результат: `PASS=54 FAIL=0`, exit code `0`.

Повторный запуск ничего не пересоздаёт: DDL/seed пропускаются, выполняется только
проверка. Полезные флаги: `-VerifyDb` (только проверка существующей базы),
`-InitDb` (явная инициализация, падает на непустой базе), `-RecreateDb` (удаляет том
`toirprof-postgres-data` — только осознанно).

Ручной вариант того же:

```powershell
# Только для новой пустой базы. На существующей используйте bootstrap -VerifyDb.
docker compose --env-file .env -f db/compose.yaml up -d --wait
foreach ($f in '01_schema.sql','02_functions.sql','03_triggers.sql','04_seed.sql','05_verify.sql') {
    docker exec toirprof-postgres psql -X -q -v ON_ERROR_STOP=1 -U toirprof -d toirprof -f "/sql/$f"
    if ($LASTEXITCODE -ne 0) { throw "Ошибка при выполнении $f" }
}
```

Не повторяйте ручное применение `01_schema.sql` и `04_seed.sql` на заполненной
базе: DDL и seed намеренно неидемпотентны.

`--env-file .env` обязателен: без него compose читает `db/.env`, и пароль может
разойтись с тем, что видит API. SQL-файлы смонтированы в контейнер как `/sql`
(см. `db/compose.yaml`), поэтому `docker cp` не нужен.

Ни `.env`, ни `db/.env` в Git не попадают — только `.env.example`/`db/.env.example`.

### 2. API

```powershell
cd api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000
```

Swagger: <http://localhost:8000/api/docs>

### 3. Desktop

```powershell
cd desktop
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m app.main
```

### 4. Web

```powershell
cd web
npm install
npm run dev
```

<http://localhost:5173>

### 5. Приёмочный прогон

```powershell
# Укажите DSN именно изолированной тестовой БД (не рабочей БД).
powershell -ExecutionPolicy Bypass -File scripts/verify_all.ps1 `
  -ApiDatabaseUrl "postgresql+psycopg://USER:PASSWORD@127.0.0.1:PORT/TEST_DB"
```

Проверки получают статус `PASS`, `FAIL` или `NOT RUN`; `NOT RUN` (пропуск флагом,
отсутствие каталога/окружения) успехом не считается. Exit code `0` — только если
все проверки `PASS`. Без `-ApiDatabaseUrl` API-тесты намеренно имеют статус
`NOT RUN`: скрипт не должен угадывать БД и рисковать тестировать рабочую.

## Документация

- [PLAN.md](PLAN.md) — полный план, балльная карта, приоритеты, дорожная карта.
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — архитектура и соглашения.
- [db/README.md](db/README.md) — пакет БД.
- [docs/guides/](docs/guides/) — развёртывание и руководство пользователя.

## Текущее состояние

Основные артефакты БД, API, Desktop, Web и документации реализованы в рабочей
копии. Проверки на изолированных средах: SQL 54/54; API 151 тест; Desktop 112
тестов (включая отдельную приёмочную группу 5/5); Web 24 теста, typecheck и
production build. Это результаты разработки, не выставленные баллы. Перед сдачей
обязательны фиксация всех исходников в Git и полный прогон из чистого клона.

Приёмочный скрипт `scripts/verify_all.ps1` возвращает `PASS`/`FAIL`/`NOT RUN`;
пропуски не считаются успехом. Тесты API запускаются только при явном указании
изолированного `DATABASE_URL`.

## Лицензия

Учебный проект. Исходные документы соревнования — в `reference/`.
