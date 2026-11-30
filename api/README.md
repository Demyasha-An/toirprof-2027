Describe API

Один каталог — ``api/``. Всё, что ниже, создано в рамках Milestone 1
(вертикальный срез: health, auth, RBAC, оборудование, виды ТО, envelope, ошибки).

Технологии: Python 3.13, FastAPI, SQLAlchemy 2 (psycopg 3), Pydantic v2,
PyJWT (HS256), bcrypt, pytest + httpx.

Структура
---------

::

    api/
    ├── pyproject.toml
    ├── app/
    │   ├── main.py            сборка приложения, CORS, /api/health
    │   ├── core/
    │   │   ├── config.py      pydantic-settings (.env из корня, api/, db/)
    │   │   ├── db.py          engine, SessionLocal, get_db
    │   │   ├── security.py    bcrypt, JWT, get_current_user
    │   │   ├── rbac.py        require_roles, ограничение мастера цехом
    │   │   └── errors.py      конверт, ApiError, обработчики 400/401/403/409/500
    │   ├── models/            SQLAlchemy-модели всех 14 таблиц
    │   ├── schemas/           Envelope, Page, auth, equipment, maintenance
    │   ├── services/          бизнес-логика (роутеры без SQL)
    │   └── api/v1/            auth, equipment, maintenance_types
    ├── tools/
    │   └── fix_demo_passwords.py
    └── tests/                 pytest (транзакция с откатом)

Запуск
------

::

    cd api
    py -3.13 -m venv .venv
    .venv\\Scripts\\python.exe -m pip install -e ".[dev]"
    .venv\\Scripts\\python.exe tools\\fix_demo_passwords.py   # seed-пароль «toirprof»
    .venv\\Scripts\\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

Swagger: http://127.0.0.1:8000/api/docs · OpenAPI: http://127.0.0.1:8000/api/openapi.json

Тесты::

    cd api
    .venv\\Scripts\\python.exe -m pytest -q

Примечание о паролях
--------------------

В ``db/sql/04_seed.sql`` вместо bcrypt-хеша стоит строка-заглушка
``$2a$11$DEMOONLY...`` (63 символа, bcrypt её отвергает). Поэтому вход по
документированному паролю ``toirprof`` без шага
``tools/fix_demo_passwords.py`` невозможен. Скрипт меняет только значение
поля ``users.password_hash`` в текущей базе; схема и файлы ``db/`` не
затрагиваются. Скрипт идемпотентен.

Реализованные эндпоинты
-----------------------

============================= ====== ===================================== =================
Эндпоинт                      Код    Роли / доступ                         Описание
============================= ====== ===================================== =================
GET  /api/health              200    без токена                            статус + БД
POST /api/auth/login          200    без токена                            `{accessToken, tokenType, expiresIn, user}`
GET  /api/auth/me             200    любой авторизованный                  профиль, роль, цех, бригады
GET  /api/equipment           200    любой; мастер — только свой цех       список, фильтры, поиск, пагинация
GET  /api/equipment/{id}      200    любой; мастер — только свой цех       карточка + история + заявки
POST /api/equipment           201    admin/engineer/master                 создание
PUT  /api/equipment/{id}      200    admin/engineer/master                 частичное обновление
DELETE /api/equipment/{id}    200    409 при заявках/графике               удаление
PATCH /api/equipment/{id}/status 200 admin/engineer/master                 смена статуса (история — триггером)
GET  /api/maintenance-types   200    любой                                 справочник (?includeInactive=true)
POST /api/maintenance-types   201    admin/engineer                        создание
PUT  /api/maintenance-types/{id}  200 admin/engineer                       409 при деактивации с активным графиком
DELETE /api/maintenance-types/{id} 200 admin/engineer                      409 если используется
============================= ====== ===================================== =================

Ошибки
------

Все ответы — ``{success, data, message, error_code}``:

- 400 ``VALIDATION_ERROR`` — поле в ``message`` и ``data.field``;
- 401 ``UNAUTHORIZED`` / ``INVALID_CREDENTIALS`` / ``TOKEN_EXPIRED`` / ``INVALID_TOKEN``;
- 403 ``FORBIDDEN`` / ``USER_DISABLED``;
- 404 ``NOT_FOUND``;
- 409 ``CONFLICT`` — уникальность, FK, триггеры БД (сообщения переведены);
- 500 ``INTERNAL_ERROR`` — без стектрейса, стек — в лог.

Осталось на Milestone 2
-----------------------

Справочники (цеха, роли, материалы, бригады, пользователи), график ТО
(``upcoming``/``overdue``/создание заявки), заявки (жизненный цикл,
материалы, стоимость), аналитика (dashboard, простои, топ-5, бригады),
отчёты PDF/XLSX с временными ссылками, SSE.
