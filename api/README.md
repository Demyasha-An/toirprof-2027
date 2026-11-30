ТОиР-Проф — REST API
=====================

Один каталог — ``api/``. Сделано в рамках **Milestone 1** (вертикальный срез:
health, auth, RBAC, оборудование, виды ТО) и **Milestone 2** (справочники,
график ТО, заявки с жизненным циклом, аналитика).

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
    │   │   ├── rbac.py        роли по операциям, ограничение мастера цехом
    │   │   └── errors.py      конверт, ApiError, перевод ошибок БД, 400/401/403/409/500
    │   ├── models/            SQLAlchemy-модели всех 14 таблиц
    │   ├── schemas/           Envelope, Page, auth, equipment, maintenance,
    │   │                      references, schedule, work_order, analytics
    │   ├── services/          бизнес-логика (роутеры без SQL)
    │   └── api/v1/            auth, equipment, maintenance, references,
    │                          schedule, work_orders, analytics
    └── tests/                 pytest (транзакция с откатом)

Запуск
------

::

    cd api
    py -3.13 -m venv .venv
    .venv\\Scripts\\python.exe -m pip install -e ".[dev]"
    .venv\\Scripts\\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

Swagger: http://127.0.0.1:8000/api/docs · OpenAPI: http://127.0.0.1:8000/api/openapi.json

Тесты::

    cd api
    .venv\\Scripts\\python.exe -m pytest -q

Пароли
------

В ``db/sql/04_seed.sql`` у всех учётных записей один и тот же **валидный**
bcrypt-хеш пароля ``toirprof`` (``$2b$11$…``, cost 11, сгенерирован
``bcrypt.hashpw``). Вход работает сразу после применения seed — без
дополнительных скриптов. Демо-пользователи: ``admin@pmz.ru`` (администратор),
``gromov@pmz.ru`` (руководитель), ``belov@pmz.ru`` (инженер),
``ivanov@pmz.ru`` (мастер МСЦ), ``kuznetsov@pmz.ru`` (член бригады).

Эндпоинты
---------

Легенда ролей: ``—`` без токена; ``any`` любой авторизованный;
``admin/engineer/master`` — запись по операции; ``admin`` — только админ;
``master@ws`` — мастер ограничен своим цехом.

============= ============================== ====== ========================== =================================
Метод         Путь                            Код    Роли                       Описание
============= ============================== ====== ========================== =================================
GET           /api/health                    200    —                          статус + БД
POST          /api/auth/login                200    —                          `{accessToken, tokenType, expiresIn, user}`
GET           /api/auth/me                   200    any                        профиль, роль, цех, бригады
------------- ------------------------------ ------ -------------------------- ---------------------------------
GET           /api/equipment                 200    any; master@ws             список, фильтры, поиск, пагинация
GET           /api/equipment/select          200    any; master@ws             лёгкий список {id, label}
GET           /api/equipment/{id}            200    any; master@ws             карточка + история + заявки
POST          /api/equipment                 201    admin/engineer/master      создание
PUT           /api/equipment/{id}            200    admin/engineer/master      частичное обновление
DELETE        /api/equipment/{id}            200    409 при заявках/графике    удаление
PATCH         /api/equipment/{id}/status     200    admin/engineer/master      смена статуса
GET           /api/maintenance-types         200    any                        справочник видов ТО
POST          /api/maintenance-types         201    admin/engineer             создание
PUT           /api/maintenance-types/{id}    200    admin/engineer             409 при деактивации с графиком
DELETE        /api/maintenance-types/{id}    200    admin/engineer             409 если используется
------------- ------------------------------ ------ -------------------------- ---------------------------------
GET           /api/workshops                 200    any                        справочник цехов
GET           /api/roles                     200    any                        справочник ролей
GET           /api/materials                 200    any                        список, поиск, пагинация
GET           /api/materials/select          200    any                        лёгкий список {id, label}
GET           /api/materials/shortages       200    any                        остаток ≤ минимума (дефицит)
GET           /api/materials/{id}            200    any                        карточка
POST          /api/materials                 201    admin/engineer             создание (SKU уникален → 409)
PUT           /api/materials/{id}            200    admin/engineer             изменение (остаток — через receipt)
DELETE        /api/materials/{id}            200    admin/engineer             409 если списывался
POST          /api/materials/{id}/receipt     200    admin/engineer             поступление (qty ≤ 0 → 400)
GET           /api/crews                     200    any; master@ws             список бригад
GET           /api/crews/select              200    any; master@ws             лёгкий список
GET           /api/crews/{id}                200    any; master@ws             состав + активные заявки + загруженность
POST          /api/crews                     201    admin                      создание
PUT           /api/crews/{id}                200    admin                      изменение
DELETE        /api/crews/{id}                200    admin                      409 если есть заявки
POST          /api/crews/{id}/members        200    admin                      добавить члена (тело {userId})
POST          /api/crews/{id}/members/{uid}  200    admin                      добавить члена (в пути)
DELETE        /api/crews/{id}/members/{uid}  200    admin                      удалить члена
GET           /api/users                     200    admin                      список, поиск, фильтры
GET           /api/users/select              200    any                        лёгкий список
GET           /api/users/{id}                200    admin                      карточка
POST          /api/users                     201    admin                      создание (email/phone → 409)
PUT           /api/users/{id}                200    admin                      изменение
PATCH         /api/users/{id}/active         200    admin                      деактивация вместо удаления
DELETE        /api/users/{id}                409    admin                      физическое удаление запрещено
------------- ------------------------------ ------ -------------------------- ---------------------------------
GET           /api/maintenance-schedule      200    any; master@ws             график, фильтры, пагинация
GET           /api/maintenance-schedule/upcoming  200 any; master@ws           ближайшие (days=7)
GET           /api/maintenance-schedule/overdue   200 any; master@ws           просроченные (isOverdue)
GET           /api/maintenance-schedule/{id} 200    any; master@ws             карточка записи
POST          /api/maintenance-schedule      201    admin/engineer/master      создание записи (дубль слота → 409)
PUT           /api/maintenance-schedule/{id} 200    admin/engineer/master      изменение
DELETE        /api/maintenance-schedule/{id} 200    admin/engineer/master      409 если создана заявка
PATCH         /api/maintenance-schedule/{id}/status 200 admin/engineer/master смена статуса
POST          /api/maintenance-schedule/{id}/plan   201 admin/engineer/master  создать заявку из записи (повтор → 409)
------------- ------------------------------ ------ -------------------------- ---------------------------------
GET           /api/work-orders               200    any; master@ws             список, фильтры, поиск, сортировка
GET           /api/work-orders/select        200    any                        лёгкий список
GET           /api/work-orders/by-number/{n} 200    any; master@ws             заявка по номеру Z-РРРР-NNNN
GET           /api/work-orders/{id}          200    any; master@ws             карточка + материалы + таймлайн
POST          /api/work-orders               201    admin/engineer/master      создание (номер — БД)
PUT           /api/work-orders/{id}          200    admin/engineer/master      изменение (терминальные — 409)
PATCH         /api/work-orders/{id}/status   200    admin/engineer/master      переход по матрице (недопустимый → 409)
POST          /api/work-orders/{id}/crew     200    admin/engineer/master      назначить бригаду (пересечение → 409)
POST          /api/work-orders/{id}/start    200    admin/engineer/master      фактическое начало → «В работе»
POST          /api/work-orders/{id}/complete 200    admin/engineer/master      завершение + списание (недостаток → 409)
POST          /api/work-orders/{id}/close    200    admin/master               закрытие → «Закрыта»
GET           /api/work-orders/{id}/materials 200   any; master@ws             списания материалов
GET           /api/work-orders/{id}/cost     200    any; master@ws             стоимость материалов
------------- ------------------------------ ------ -------------------------- ---------------------------------
GET           /api/dashboard/summary         200    any; master@ws             KPI дашборда + срезы
GET           /api/analytics                 200    any; master@ws             распределения + тренд (day/week/month)
GET           /api/analytics/downtime        200    any; master@ws             динамика простоев + топ-5
GET           /api/analytics/crews           200    any                          рейтинг бригад
============= ============================== ====== ========================== =================================

Параметры запросов (Milestone 2)
--------------------------------

**GET /api/work-orders**: ``workshopId, status, priority, orderType, assignedCrewId,
equipmentId, dateFrom, dateTo, search, sort(createdAt|number|priority|status|plannedStart),
order(asc|desc), page, pageSize``.

**GET /api/maintenance-schedule**: ``workshopId, equipmentId, maintenanceTypeId, status,
dateFrom, dateTo, page, pageSize``; ``/upcoming?days=7&workshopId``; ``/overdue?workshopId``.

**GET /api/materials**: ``search, includeInactive, onlyShortage, page, pageSize``.

**GET /api/users**: ``search, role, workshopId, includeInactive, page, pageSize``.

**GET /api/analytics***: ``dateFrom, dateTo, workshopId, period(day|week|month)``
(по умолчанию — последние 30 дней).

Примеры curl
------------

Вход и токен::

    TOKEN=$(curl -s -X POST http://127.0.0.1:8000/api/auth/login \\
      -H "Content-Type: application/json" \\
      -d '{"email":"admin@pmz.ru","password":"toirprof"}' | jq -r .data.accessToken)

Заявки — полный цикл::

    # создать плановую
    curl -s -X POST http://127.0.0.1:8000/api/work-orders \\
      -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \\
      -d '{"orderType":"Плановая","priority":"Средний","equipmentId":2,
           "title":"ТО станка","plannedStart":"2027-02-01","plannedEnd":"2027-02-03"}'

    # аварийная без причины -> 400 с полем failureReason
    curl -s -X POST http://127.0.0.1:8000/api/work-orders \\
      -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \\
      -d '{"orderType":"Аварийная","priority":"Высокий","equipmentId":2,"title":"Авария"}'

    curl -s -X POST http://127.0.0.1:8000/api/work-orders/15/crew \\
      -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"crewId":1}'
    curl -s -X POST http://127.0.0.1:8000/api/work-orders/15/start -H "Authorization: Bearer $TOKEN"
    curl -s -X POST http://127.0.0.1:8000/api/work-orders/15/complete \\
      -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \\
      -d '{"completionReport":"Готово","materials":[{"materialId":1,"quantity":2}]}'
    curl -s -X POST http://127.0.0.1:8000/api/work-orders/15/close \\
      -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{}'
    curl -s http://127.0.0.1:8000/api/work-orders/15/cost -H "Authorization: Bearer $TOKEN"

График ТО — создание заявки из записи::

    curl -s "http://127.0.0.1:8000/api/maintenance-schedule?status=Запланировано" -H "Authorization: Bearer $TOKEN"
    curl -s -X POST http://127.0.0.1:8000/api/maintenance-schedule/4/plan -H "Authorization: Bearer $TOKEN"

Справочники и склад::

    curl -s http://127.0.0.1:8000/api/materials/shortages -H "Authorization: Bearer $TOKEN"
    curl -s -X POST http://127.0.0.1:8000/api/materials/1/receipt \\
      -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"quantity":5}'
    curl -s -X PATCH http://127.0.0.1:8000/api/users/9/active \\
      -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"isActive":false}'

Аналитика::

    curl -s "http://127.0.0.1:8000/api/dashboard/summary" -H "Authorization: Bearer $TOKEN"
    curl -s "http://127.0.0.1:8000/api/analytics?dateFrom=2026-01-01&dateTo=2026-12-31&period=month" \\
      -H "Authorization: Bearer $TOKEN"
    curl -s "http://127.0.0.1:8000/api/analytics/downtime?period=week" -H "Authorization: Bearer $TOKEN"
    curl -s "http://127.0.0.1:8000/api/analytics/crews" -H "Authorization: Bearer $TOKEN"

Ошибки
------

Все ответы — ``{success, data, message, error_code}``:

- 400 ``VALIDATION_ERROR`` — поле в ``message`` и ``data.field`` (включая бизнес-
  валидацию: аварийная без причины, неверные даты, недопустимые статусы и роли);
- 401 ``UNAUTHORIZED`` / ``INVALID_CREDENTIALS`` / ``TOKEN_EXPIRED`` / ``INVALID_TOKEN``;
- 403 ``FORBIDDEN`` / ``USER_DISABLED`` — роль не подходит, мастер чужого цеха;
- 404 ``NOT_FOUND`` — объект по id/номеру не найден;
- 409 ``CONFLICT`` — уникальность, FK, нарушение триггеров БД (переход статуса,
  занятость бригады, недостаток материала, отмена после начала, повторное
  создание заявки из записи, удаление пользователя/используемых объектов);
- 500 ``INTERNAL_ERROR`` — без стектрейса, стек — в лог.

Сообщения 409 намеренно содержательны: триггеры БД добавляют номер заявки,
номер занятой заявки, требуемое и доступное количество материала.

Осталось (Milestone 3)
----------------------

Отчёты PDF/XLSX с временной ссылкой, SSE (``/api/dashboard/events``), rate
limit 429, отдельный ``docs/api/`` и ``POST /api/auth/register``.
