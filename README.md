# ТОиР-Проф 2027

Полный программный комплекс для чемпионата «Профессионалы 2027», компетенция «Программные решения для бизнеса»: учёт технического обслуживания и ремонта оборудования АО «ПМЗ».

## Состав

| Каталог | Что внутри | Баллы |
|---|---|---:|
| `db/` | PostgreSQL: 14 таблиц, ограничения, триггеры, функции, seed, 54 проверки, ERD, словарь | 13,85 |
| `api/` | FastAPI: JWT, RBAC, CRUD, жизненный цикл заявок, аналитика, отчёты, SSE | 10,70 |
| `desktop/` | PySide6: нативный клиент, все экраны, офлайн-очередь, автоблокировка | 17,40 |
| `web/` | React + TypeScript: SPA, дашборд, аналитика, графики, SSE | 20,40 |
| `docs/` | Диаграммы, API, руководства, презентация | 31,25 |
| `tests/` | Сквозные и приёмочные проверки | 8,00 |

Подробности — в [PLAN.md](PLAN.md).

## Быстрый старт

### 1. База данных

```powershell
docker desktop start          # если демон ещё не запущен
cd db
docker compose up -d
docker exec toirprof-postgres psql -v ON_ERROR_STOP=1 -U toirprof -d toirprof -q -f /sql/01_schema.sql
docker exec toirprof-postgres psql -v ON_ERROR_STOP=1 -U toirprof -d toirprof -q -f /sql/02_functions.sql
docker exec toirprof-postgres psql -v ON_ERROR_STOP=1 -U toirprof -d toirprof -q -f /sql/03_triggers.sql
docker exec toirprof-postgres psql -v ON_ERROR_STOP=1 -U toirprof -d toirprof -q -f /sql/04_seed.sql
docker exec toirprof-postgres psql -v ON_ERROR_STOP=1 -U toirprof -d toirprof -q -f /sql/05_verify.sql
```

Ожидание: `ИТОГО: все проверки пройдены` (54/54).

Либо одной командой из корня: `powershell -ExecutionPolicy Bypass -File scripts/bootstrap.ps1`.

### 2. API

```powershell
cd api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
uvicorn app.main:app --reload --port 8000
```

Swagger: <http://localhost:8000/docs>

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

## Документация

- [PLAN.md](PLAN.md) — полный план, балльная карта, приоритеты, дорожная карта.
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — архитектура и соглашения.
- [db/README.md](db/README.md) — пакет БД.
- [docs/guides/](docs/guides/) — развёртывание и руководство пользователя.

## Статус

| Модуль | Готовность |
|---|---|
| БД (А.4 + Б.1) | 100 % |
| API (Б.2 + Г.3) | 0 % |
| Диаграммы (А.1–А.3) | 0 % |
| Desktop (Б.3) | 0 % |
| Web (Б.4) | 0 % |
| Тесты (В.1) | 0 % |
| Документация (Г.1–Г.6) | 0 % |

## Лицензия

Учебный проект. Исходные документы соревнования — в `reference/`.
