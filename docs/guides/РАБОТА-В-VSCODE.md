# Работа в VS Code

Практическая инструкция для показа и отладки ТОиР-Проф из VS Code без ручного
ввода PowerShell-команд. Конфигурации лежат в `.vscode/launch.json` и
`.vscode/tasks.json` и используют уже существующие скрипты и manifests проекта.

Связанные документы: [РАЗВЁРТЫВАНИЕ.md](РАЗВЁРТЫВАНИЕ.md),
[ТЕСТИРОВАНИЕ.md](ТЕСТИРОВАНИЕ.md), [../../web/README.md](../../web/README.md),
[../../desktop/README.md](../../desktop/README.md).

## 1. Что открывать

Откройте в VS Code **корень репозитория** `ТОиР-Проф-2027`, а не отдельный
каталог `api/`, `desktop/` или `web/`:

`File → Open Folder… → …\ТОиР-Проф-2027`

Только в этом случае VS Code видит общие `.vscode/*` и относительные пути
`${workspaceFolder}/api`, `${workspaceFolder}/desktop`, `${workspaceFolder}/web`.

## 2. Требования и расширения

| Компонент | Версия | Для чего |
|---|---|---|
| Docker Desktop | 24+ | PostgreSQL 17 (`toirprof-postgres`) |
| Python | 3.13 (API допускает 3.11+) | API и Desktop |
| Node.js + npm | 20+ | Web (Vite) |
| VS Code | любая актуальная | запуск и отладка |

Нужны только два расширения:

- **Python** — `ms-python.python`;
- **Python Debugger** — `ms-python.debugpy` (тип `debugpy` в `launch.json`).

Они перечислены в `.vscode/extensions.json`; другие расширения не требуются.
`.gitignore` по-прежнему игнорирует `.vscode/`, но для трёх файлов
`launch.json`, `tasks.json`, `extensions.json` добавлены явные `!`-исключения.
Локальные настройки VS Code в репозиторий не попадают.

## 3. Быстрый старт

1. Откройте корень репозитория в VS Code.
2. Установите рекомендованные расширения Python и Python Debugger.
3. `Ctrl+Shift+P → Python: Select Interpreter` и выберите **Python 3.13**
   (в том числе интерпретатор, установленный через uv). От этого выбора зависит
   задача создания `desktop/.venv`; путь в конфигурации не захардкожен.
4. `Terminal → Run Task… → Подготовка: bootstrap (первый запуск)`.
   Задача вызывает существующий `scripts/bootstrap.ps1` и делает первичную
   подготовку: создаёт `.env` из `.env.example`, генерирует секреты, синхронизирует
   `db/.env`, поднимает PostgreSQL, применяет SQL **только к пустой БД**, ставит
   базовые зависимости API и Web.
5. `Terminal → Run Task… → Окружение: Desktop (venv + зависимости)`.
   Задача использует выбранный интерпретатор через
   `${command:python.interpreterPath}` и предварительно проверяет, что это
   Python 3.13: на 3.15 она остановится с понятным сообщением, а не создаст
   несовместимый venv. Если `desktop/.venv` уже существует (как в текущей рабочей
   копии), шаг можно пропустить. Альтернатива без задачи:
   `Python: Create Environment → Venv → Python 3.13`.
6. `Terminal → Run Task… → Окружение: API dev-зависимости`.
   Bootstrap ставит API без extra `dev`, а `pytest` и `httpx` нужны для
   API-тестов; задача выполняет `pip install -e .[dev]`.
7. `Run and Debug → API: FastAPI (debug, .env) → F5`.
   Проверка: `http://127.0.0.1:8000/api/health` должен вернуть `database: "ok"`.
8. `Run and Debug → Desktop: PySide6 (debug) → F5`.
   Вход: `admin@pmz.ru`, пароль `toirprof` (демо-seed из `db/sql/04_seed.sql`).
9. `Terminal → Run Task… → Web: dev (Vite 5173)`.
   Откройте `http://localhost:5173`; dev-сервер проксирует `/api` на
   `http://127.0.0.1:8000`.

## 4. Конфигурации запуска

Файл `.vscode/launch.json`, тип `debugpy`.

| Конфигурация | Что запускает | Когда использовать |
|---|---|---|
| **API: FastAPI (debug, .env)** | `uvicorn app.main:app` на `127.0.0.1:8000`, настройки из корневого `.env` и `db/.env` | Обычный запуск и отладка API |
| **API: FastAPI (debug, тестовая БД)** | то же, но `DATABASE_URL` берётся из защищённого ввода | Проверка API на изолированной БД |
| **Desktop: PySide6 (debug)** | `python -m app.main`, `TOIRPROF_API_URL` и таймаут автоблокировки из ввода | Обычный запуск Desktop |
| **Desktop: PySide6 (демо, без автоблокировки)** | то же, `TOIRPROF_IDLE_LOCK_SECONDS=0` | Показ преподавателю без внезапной блокировки |

`F5` — с отладкой, `Ctrl+F5` — без отладки. Точки останова работают в `api/app`,
`desktop/app` и `desktop/tests`.

### Автоблокировка Desktop

По умолчанию клиент блокируется через **15 секунд** бездействия
(`desktop/app/config.py`, `TOIRPROF_IDLE_LOCK_SECONDS=15`). Это требование
критерия, поэтому значение по умолчанию не меняется.

Для показа используйте конфигурацию **Desktop: PySide6 (демо, без автоблокировки)**
или создайте `desktop/.env` (файл уже в `desktop/.gitignore`) со строкой:

```dotenv
TOIRPROF_IDLE_LOCK_SECONDS=0
```

`desktop/.env` содержит только настройки клиента, не секреты БД; всё равно не
коммитьте его. Если нужно вернуть штатное поведение — уберите строку или
установите `15`.

## 5. Задачи VS Code

Файл `.vscode/tasks.json`, тип `process`; shell-скрипты проектом не добавляются.

| Задача | Что делает |
|---|---|
| `Подготовка: bootstrap (первый запуск)` | Создаёт `.env`/`db/.env`, БД и API/Web-зависимости; SQL — только на пустой БД |
| `Окружение: проверить Python 3.13` | Проверяет выбранный в VS Code интерпретатор; на 3.15 останавливает задачу |
| `Окружение: Desktop (venv + зависимости)` | Создаёт `desktop/.venv` выбранным Python 3.13 и ставит `desktop/requirements.txt` |
| `Окружение: API dev-зависимости` | Ставит `pytest` и `httpx` в `api/.venv` (`-e .[dev]`) |
| `Окружение: Web npm ci` | Переустанавливает `web/node_modules` через `npm.cmd` |
| `API: запустить (8000)` | `uvicorn app.main:app --reload` на `127.0.0.1:8000` |
| `API: проверить /api/health` | Запрашивает локальный health-check |
| `Desktop: запустить` | `python -m app.main` с вводом URL API и таймаута блокировки |
| `Web: dev (Vite 5173)` | `npm.cmd run dev`, dev-сервер на `localhost:5173` |
| `Web: build`, `Web: typecheck`, `Web: test` | Сборка, проверка типов, vitest |
| `DB: запустить существующий контейнер` | `docker start toirprof-postgres`; SQL/seed не применяет |
| `DB: статус` | Состояние и health контейнера |
| `DB: проверка 05_verify.sql` | Только чтение: 54 проверки в транзакции с `ROLLBACK` |
| `DB: остановить`, `DB: логи` | Остановка без удаления тома и последние 100 строк лога |
| `Тесты: Desktop unit` | Все unit-тесты Desktop |
| `Тесты: acceptance (ровно 5)` | Только `pytest -m acceptance`: пять обязательных тестов |
| `Тесты: API (изолированная БД)` | API-pytest только с явно введённым `DATABASE_URL` |
| `Тесты: Web` | `npm.cmd run test` (vitest) |

### Почему npm вызывается через `cmd.exe`

В PowerShell команда `npm` может разрешиться в `npm.ps1`; при строгой
`ExecutionPolicy` это даёт ошибку запуска скрипта. Задачи вызывают
`cmd.exe /d /c npm.cmd …`, поэтому политика PowerShell их не блокирует.
Вручную в PowerShell тоже используйте `npm.cmd`, а не `npm`.

## 6. Переменные окружения и секреты

| Файл | Кто читает | Коммитить |
|---|---|---|
| корневой `.env` | Docker Compose, API (`api/app/core/config.py`), bootstrap | **Нет** |
| `db/.env` | API и `docker compose` при запуске из `db/`; синхронизирует bootstrap | **Нет** |
| `desktop/.env` | Desktop (`TOIRPROF_*`) | **Нет** |
| `web/.env.local` | Vite (`VITE_API_*`) | **Нет** |
| `.env.example`, `db/.env.example`, `desktop/.env.example`, `web/.env.example` | шаблоны | Да |

Корневой `.env` — источник истины для `POSTGRES_PASSWORD`, `DATABASE_URL`,
`JWT_SECRET`. `db/.env` создаёт и синхронизирует `scripts/bootstrap.ps1`.

**Не копируйте `.env.example` в `.env` вручную и не оставляйте в нём непустой
`DATABASE_URL` с `replace_with_…`**: API увидит неверный непустой DSN. Запустите
`Подготовка: bootstrap` — он заменит плейсхолдеры. Если настраиваете `.env`
вручную, оставьте `DATABASE_URL=` пустым: API соберёт строку из `POSTGRES_*`
и пароля.

`launch.json` не содержит паролей и DSN: обычный API читает `.env`, а тестовый
вариант спрашивает `DATABASE_URL` через `promptString` с `password: true`.
Значения не печатаются в лог задачи. Не вставляйте секреты в `tasks.json`,
`launch.json`, README, скриншоты и сообщения.

## 7. Порты и адреса

| Что | Адрес |
|---|---|
| API | `http://127.0.0.1:8000` |
| Swagger | `http://127.0.0.1:8000/api/docs` |
| OpenAPI JSON | `http://127.0.0.1:8000/api/openapi.json` |
| Web (Vite) | `http://localhost:5173` |
| Web preview | `http://localhost:4173` |
| PostgreSQL | `127.0.0.1:55433` |
| Контейнер БД | `toirprof-postgres` |
| Том БД | `toirprof-postgres-data` |

Vite по умолчанию проксирует `/api` на `127.0.0.1:8000` (`web/vite.config.ts`).
Если API занят другим портом, создайте `web/.env.local`:

```dotenv
VITE_API_PROXY=http://127.0.0.1:8020
```

`VITE_API_URL` оставьте пустым, чтобы браузер работал с относительным `/api` и
не упирался в CORS. `web/.env.local` игнорируется Git.

## 8. База данных: существующая и чистая

### Ежедневный запуск существующей БД

`DB: запустить существующий контейнер` делает только `docker start
toirprof-postgres`. Он не применяет SQL, не создаёт новый том и не трогает
данные. Если контейнера нет, задача завершится ошибкой — это ожидаемо: сначала
нужен `Подготовка: bootstrap`.

Проверки:

1. `DB: статус` — `running / health=healthy`;
2. `DB: проверка 05_verify.sql` — 54/54 PASS, изменения откатываются;
3. `API: проверить /api/health` — `database: "ok"`.

`DB: остановить` делает `docker stop` и сохраняет том. Не используйте
`docker compose down -v` и не удаляйте `toirprof-postgres-data` на рабочей БД.

### Первичная подготовка и demo seed

`Подготовка: bootstrap` — единственная задача, которая может создать `.env`,
`db/.env`, контейнер и том при первом запуске. Она:

- не вызывает `-RecreateDb` и не удаляет существующий том;
- применяет `01_schema.sql` … `04_seed.sql` только если в `public` нет таблиц;
- на уже инициализированной БД выполняет только `05_verify.sql`;
- не печатает значения сгенерированных пароля и JWT.

Демо-seed — это `db/sql/04_seed.sql`: 16 единиц оборудования, 16 пользователей,
14 заявок, 22 записи графика, 10 материалов; пароль всех демо-учёток `toirprof`.
Он применяется только вместе с чистой инициализацией. Не запускайте
`01_schema.sql`/`04_seed.sql` повторно на заполненной базе: они неидемпотентны.
Для чистой переинициализации с удалением данных есть только явный
`scripts/bootstrap.ps1 -RecreateDb`; в задачах VS Code его нет.

## 9. Тесты

### Пять acceptance-тестов Desktop

Отдельная задача **`Тесты: acceptance (ровно 5)`** запускает
`python -m pytest -m acceptance -q` в `desktop/`. Маркер `acceptance` стоит
только на пяти тестах из `desktop/tests/test_acceptance_calculations.py`:

1. `test_emergency_work_order_without_failure_reason_is_rejected`;
2. `test_work_order_rejects_equal_and_reversed_planned_dates`;
3. `test_downtime_hours_counts_full_interval`;
4. `test_total_material_cost_sums_quantity_times_price`;
5. `test_negative_quantities_and_prices_are_not_counted`.

Эти тесты не используют БД, сеть, Qt-окна и файловую систему. Остальные
unit-тесты Desktop запускаются задачей `Тесты: Desktop unit` и остаются
регрессией.

### API-тесты только с изолированной БД

Перед первым запуском API-тестов выполните `Окружение: API dev-зависимости`:
`bootstrap` ставит только базовые зависимости API, а тестам нужны `pytest` и
`httpx` из extra `dev`.

Задача **`Тесты: API (изолированная БД)`** перед запуском `pytest` требует
ввести `DATABASE_URL` в защищённом поле. Это сделано намеренно:
`api/tests/conftest.py` подключается к `settings.database_uri`, а без явного
`DATABASE_URL` API взял бы рабочую строку из `.env`.

Правила:

1. Используйте отдельную БД, например `toirprof_test`, а не рабочую `toirprof`.
2. Схема и seed в тестовой БД должны быть применены; тесты откатывают свои
   транзакции, но не должны работать на боевых данных.
3. Для API-тестов запускайте API-конфигурацию **API: FastAPI (debug, тестовая
   БД)** с тем же DSN, иначе тесты будут проверять другой API.
4. Никогда не указывайте внешний/рабочий DSN и не вставляйте пароль в
   `args`/`env` в файлах репозитория.
5. Единый прогон `scripts/verify_all.ps1` без `-ApiDatabaseUrl` намеренно
   оставляет API-тесты в `NOT RUN`; `NOT RUN` не считается успехом.

Однократная подготовка отдельной БД в существующем контейнере (новый том не
создаётся, рабочая `toirprof` не затрагивается):

```powershell
docker exec toirprof-postgres createdb -U toirprof toirprof_test
docker exec toirprof-postgres psql -v ON_ERROR_STOP=1 -U toirprof -d toirprof_test -f /sql/01_schema.sql
docker exec toirprof-postgres psql -v ON_ERROR_STOP=1 -U toirprof -d toirprof_test -f /sql/02_functions.sql
docker exec toirprof-postgres psql -v ON_ERROR_STOP=1 -U toirprof -d toirprof_test -f /sql/03_triggers.sql
docker exec toirprof-postgres psql -v ON_ERROR_STOP=1 -U toirprof -d toirprof_test -f /sql/04_seed.sql
docker exec toirprof-postgres psql -v ON_ERROR_STOP=1 -U toirprof -d toirprof_test -f /sql/05_verify.sql
```

Эти команды нельзя повторять на непустой тестовой БД: `01`, `02`, `04` не
идемпотентны. Рабочую БД и том `toirprof-postgres-data` они не меняют.

Введите DSN тестовой БД (база `toirprof_test`, порт `55433`) в защищённое поле;
пароль не записывайте в файлы и не вставляйте в `args` задачи.

### Web-тесты

Задача **`Тесты: Web`** запускает `npm.cmd run test` (vitest) в `web/`.
`Web: typecheck` и `Web: build` проверяют TypeScript и production-сборку.

## 10. Частые проблемы

| Симптом | Причина | Решение |
|---|---|---|
| API не подключается после клона | нет `.env`/`db/.env` | `Подготовка: bootstrap` |
| API падает на подключении к БД | `.env` содержит плейсхолдер `DATABASE_URL` | запустить bootstrap или очистить `DATABASE_URL` |
| `docker: … not found` / `cannot connect` | Docker Desktop не запущен | запустить Docker Desktop, повторить `DB: запустить…` |
| `DB: запустить` — `No such container` | контейнер ещё не создан | `Подготовка: bootstrap` (явно создаст том/контейнер) |
| `API: health` — `database: "error"` | пароль в `.env`/`db/.env` разошёлся с контейнером | bootstrap синхронизирует; при смене пароля нужно осознанно пересоздать БД |
| Задача venv падает «Выберите Python 3.13…» | в VS Code выбран Python 3.15 | `Ctrl+Shift+P → Python: Select Interpreter → Python 3.13`, затем повторить задачу |
| Web не стартует из PowerShell | `npm` → `npm.ps1` и ExecutionPolicy | задачи уже используют `npm.cmd`; вручную тоже `npm.cmd` |
| Desktop блокируется во время показа | штатные 15 с | конфигурация «демо, без автоблокировки» или `TOIRPROF_IDLE_LOCK_SECONDS=0` |
| API-тесты идут в рабочую БД | не задан явный `DATABASE_URL` | использовать задачу `Тесты: API (изолированная БД)` и только тестовый DSN |

## 11. Чек-лист перед показом

- [ ] Открыт корень `ТОиР-Проф-2027`, установлены только Python и Python Debugger.
- [ ] `Подготовка: bootstrap` выполнен; `.env` и `db/.env` есть, но не в Git.
- [ ] `DB: статус` — `healthy`; `DB: проверка 05_verify.sql` — 54/54.
- [ ] API запущен, `/api/health` возвращает `database: "ok"`.
- [ ] Desktop входит под `admin@pmz.ru` / `toirprof`; для показа выбрана
      конфигурация без автоблокировки или `TOIRPROF_IDLE_LOCK_SECONDS=0`.
- [ ] Web открывается на `http://localhost:5173` и проксирует `/api`.
- [ ] `Тесты: acceptance (ровно 5)` — 5 passed.
- [ ] API-тесты запускались только с явным DSN изолированной БД.
- [ ] В Git нет `.env`, `db/.env`, `desktop/.env`, `web/.env.local`, логов и
      сгенерированных отчётов; в `launch.json`/`tasks.json` нет паролей.
