ТОиР-Проф — REST API
=====================

Один каталог — ``api/``. Сделано в рамках **Milestone 1** (вертикальный срез:
health, auth, RBAC, оборудование, виды ТО), **Milestone 2** (справочники,
график ТО, заявки с жизненным циклом, аналитика) и **Milestone 3** (отчёты
PDF/XLSX с временной ссылкой, SSE, rate limit 429, регистрация).

Технологии: Python 3.13, FastAPI, SQLAlchemy 2 (psycopg 3), Pydantic v2,
PyJWT (HS256), bcrypt, ReportLab, openpyxl, pytest + httpx.

Структура
---------

::

    api/
    ├── pyproject.toml
    ├── app/
    │   ├── main.py            сборка приложения, CORS, rate limit, /api/health
    │   ├── core/
    │   │   ├── config.py      pydantic-settings (.env из корня, api/, db/)
    │   │   ├── db.py          engine, SessionLocal, get_db
    │   │   ├── security.py    bcrypt, JWT, get_current_user
    │   │   ├── rbac.py        роли по операциям, ограничение мастера цехом
    │   │   ├── errors.py      конверт, ApiError, перевод ошибок БД, 400/401/403/409/410/429/500
    │   │   ├── events.py      потокобезопасный SSE-брокер (asyncio.Queue)
    │   │   └── ratelimit.py   скользящее окно 60 с, 429 + Retry-After
    │   ├── models/            SQLAlchemy-модели всех 14 таблиц
    │   ├── schemas/           Envelope, Page, auth, equipment, maintenance,
    │   │                      references, schedule, work_order, analytics, reports
    │   ├── services/          бизнес-логика (роутеры без SQL)
    │   ├── reports/           PDF (ReportLab) и XLSX (openpyxl), шрифт DejaVu
    │   └── api/v1/            auth, equipment, maintenance, references,
    │                          schedule, work_orders, analytics, reports, events
    ├── var/reports/           сгенерированные файлы (UUID, не в Git)
    └── tests/                 pytest (транзакция с откатом)

Запуск
------

::

    cd api
    py -3.13 -m venv .venv
    .venv\\Scripts\\python.exe -m pip install -e ".[dev]"
    .venv\\Scripts\\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

Swagger: http://127.0.0.1:8000/api/docs · OpenAPI: http://127.0.0.1:8000/api/openapi.json

Краткое руководство по API и контракт: ``docs/api/README.md`` и
``docs/api/openapi.json``.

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
``master@ws`` — мастер ограничен своим цехом; ``*`` — ``crew_member`` только
на назначенной ему заявке (см. раздел RBAC ниже).

============= ============================== ====== ========================== =================================
Метод         Путь                            Код    Роли                       Описание
============= ============================== ====== ========================== =================================
GET           /api/health                    200    —                          статус + БД
POST          /api/auth/login                200    —                          `{accessToken, tokenType, expiresIn, user}`
GET           /api/auth/me                   200    any                        профиль, роль, цех, бригады
POST          /api/auth/register             201    —                          регистрация (роль crew_member, дубль → 409)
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
POST          /api/work-orders/{id}/start    200    admin/engineer/master/*    фактическое начало → «В работе»
POST          /api/work-orders/{id}/complete 200    admin/engineer/master/*    завершение + списание (недостаток → 409)
POST          /api/work-orders/{id}/close    200    admin/master               закрытие → «Закрыта»
GET           /api/work-orders/{id}/materials 200   any; master@ws             списания материалов
GET           /api/work-orders/{id}/cost     200    any; master@ws             стоимость материалов
------------- ------------------------------ ------ -------------------------- ---------------------------------
GET           /api/dashboard/summary         200    any; master@ws             KPI дашборда + срезы
GET           /api/analytics                 200    any; master@ws             распределения + тренд (day/week/month)
GET           /api/analytics/downtime        200    any; master@ws             динамика простоев + топ-5
GET           /api/analytics/crews           200    any                          рейтинг бригад
------------- ------------------------------ ------ -------------------------- ---------------------------------
GET           /api/reports                   200    any                          каталог типов отчётов
POST          /api/reports/export            200    any; master@ws               PDF/XLSX + ссылка (TTL 15 с)
GET           /api/reports/download/{token}  200    —                          файл по ссылке; 404/410
GET           /api/dashboard/events          200    any (Bearer или ?token=)      SSE-поток событий, ping 15 с
============= ============================== ====== ========================== =================================

RBAC для члена бригады (``crew_member``)
----------------------------------------

``crew_member`` может начать и завершить работы только на **назначенной ему**
заявке:

* ``assignedTo`` совпадает с его ``userId``; или
* он входит в бригаду ``crewId``, назначенную на заявку.

На чужую заявку — ``403 FORBIDDEN`` с сообщением «Заявка не назначена вам или
вашей бригаде…». Создание, изменение, смена статуса, назначение бригады и
закрытие для ``crew_member`` недоступны (прежние роли). Закрытие по-прежнему
только ``admin``/``master``.

``PATCH /api/work-orders/{id}/status`` не обходит бизнес-операции: переход в
«В работе» выставляет фактическое начало, в «Назначена» требует выбранную
бригаду, в «Выполнена» запрещён (используйте ``/complete`` — с отчётом и
списанием), в «Закрыта» выполняет те же проверки, что ``/close``.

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

Отчёты (Milestone 3)
--------------------

Типы и параметры ``POST /api/reports/export`` (тело
``{reportType, params:{dateFrom, dateTo, workshopId?}}``):

=============== ===== ===========================================================
``reportType``  Файл  Содержимое
=============== ===== ===========================================================
workshop-summary PDF  парк и статусы, заявки (созданы/выполнены/просрочены),
                      простой, среднее время, причины отказов, топ-5 материалов
downtime         PDF  таблица простоев + итоги + топ-5 оборудования
work-orders      XLSX реестр заявок за период: тип, статус, даты, бригада, ₽
materials        XLSX расход материалов: количество, стоимость, остаток, дефицит
=============== ===== ===========================================================

Ответ — ``{url, token, expiresAt, fileName, contentType, sizeBytes, ttlSeconds}``.
Файл пишется в ``api/var/reports/`` под именем UUID. TTL отсчитывается от
момента создания файла, а не от начала рендера. Ссылка живёт
``REPORT_TTL_SECONDS`` (по умолчанию 15 с): после — **410 Gone**, неизвестный
токен — **404**. Просроченные файлы удаляются при каждом экспорте, при этом
известный просроченный токен продолжает отвечать **410** и после уборки.
Уборка удаляет только собственные файлы отчётов (``<uuid>.pdf|xlsx``), не
затрагивая ``.gitkeep`` и чужие файлы в каталоге.

Период отчёта трактуется исторически: «просрочено» и «открыто на конец
периода» считаются на ``dateTo``, а не на текущую дату; простой в отчёте
``downtime`` обрезается границами периода.

SSE
---

``GET /api/dashboard/events?token=<JWT>`` (или ``Authorization: Bearer``) —
``text/event-stream``. События: ``work_order.created``,
``work_order.status_changed``, ``equipment.status_changed``,
``schedule.updated``, ``material.low_stock``; heartbeat ``event: ping`` каждые
15 с. Брокер потокобезопасен: сервисы публикуют событие после успешного
коммита, медленный клиент не тормозит API.

Поток фильтруется по scope пользователя: события с ``workshopId`` другого
цеха не доставляются. ``master`` видит только свой цех, ``crew_member`` —
цеха своих бригад и свой цех; ``admin``/``manager``/``engineer`` — все.
События без ``workshopId`` (например, ``material.low_stock``) считаются
общими. Query-токен не является доверенным: он проверяется той же функцией,
что и ``Authorization: Bearer`` (подпись, срок, активность пользователя);
заголовок имеет приоритет.

Rate limit
----------

Не более ``RATE_LIMIT_PER_MINUTE`` запросов в минуту с клиента (ключ — хеш
токена, без токена — IP). Превышение → **429** с ``Retry-After`` и конвертом
(``error_code=RATE_LIMIT_EXCEEDED``). Не считаются ``/api/health``, SSE,
OpenAPI и CORS preflight. Выключается ``RATE_LIMIT_ENABLED=false``.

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

Отчёты, регистрация и SSE::

    # регистрация (роль crew_member, дубль email/телефона -> 409)
    curl -s -X POST http://127.0.0.1:8000/api/auth/register \\
      -H "Content-Type: application/json" \\
      -d '{"email":"petrov@pmz.ru","phone":"+79001234567","lastName":"Петров",
           "firstName":"Пётр","password":"secret123","workshopId":1}'

    # каталог отчётов
    curl -s http://127.0.0.1:8000/api/reports -H "Authorization: Bearer $TOKEN"

    # экспорт и скачивание (ссылка живёт 15 с)
    RESP=$(curl -s -X POST http://127.0.0.1:8000/api/reports/export \\
      -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \\
      -d '{"reportType":"workshop-summary","params":{"dateFrom":"2026-01-01","dateTo":"2026-12-31","workshopId":1}}')
    URL=$(echo "$RESP" | jq -r .data.url)
    curl -s -o report.pdf "http://127.0.0.1:8000$URL"
    sleep 16
    curl -s "http://127.0.0.1:8000$URL"        # 410 REPORT_EXPIRED

    # SSE-поток (ping раз в 15 с, события изменений)
    curl -N "http://127.0.0.1:8000/api/dashboard/events?token=$TOKEN"

Ошибки
------

Все ответы — ``{success, data, message, error_code}``:

- 400 ``VALIDATION_ERROR`` — поле в ``message`` и ``data.field`` (включая бизнес-
  валидацию: аварийная без причины, неверные даты, недопустимые статусы и роли);
- 401 ``UNAUTHORIZED`` / ``INVALID_CREDENTIALS`` / ``TOKEN_EXPIRED`` / ``INVALID_TOKEN``;
- 403 ``FORBIDDEN`` / ``USER_DISABLED`` — роль не подходит, мастер чужого цеха;
- 404 ``NOT_FOUND`` — объект, номер или токен отчёта не найден;
- 409 ``CONFLICT`` — уникальность, FK, нарушение триггеров БД (переход статуса,
  занятость бригады, недостаток материала, отмена после начала, повторное
  создание заявки из записи, удаление пользователя/используемых объектов,
  дубль email/телефона при регистрации);
- 410 ``REPORT_EXPIRED`` — срок действия ссылки на отчёт истёк;
- 429 ``RATE_LIMIT_EXCEEDED`` — превышен лимит запросов, заголовок ``Retry-After``;
- 500 ``INTERNAL_ERROR`` — без стектрейса, стек — в лог.

Сообщения 409 намеренно содержательны: триггеры БД добавляют номер заявки,
номер занятой заявки, требуемое и доступное количество материала.

Настройки (Milestone 3)
-----------------------

=============== ========= ====================================================
Переменная      По умолч. Назначение
=============== ========= ====================================================
``REPORT_TTL_SECONDS``   15   жизнь ссылки на отчёт, с
``REPORT_DIR``            —    каталог файлов (по умолчанию ``api/var/reports``)
``SSE_HEARTBEAT_SECONDS`` 15   период ``event: ping``
``RATE_LIMIT_ENABLED``  true   включён ли rate limit
``RATE_LIMIT_PER_MINUTE`` 120  запросов в минуту с клиента
=============== ========= ====================================================

Тесты
-----

::

    cd api
    .venv\\Scripts\\python.exe -m pytest -q

Покрыто: auth/register, RBAC, CRUD, жизненный цикл заявок, аналитика, отчёты
(экспорт PDF/XLSX, MIME, скачивание, 410 после TTL), SSE (брокер, поток,
heartbeat, событие создания заявки), rate limit (429 + ``Retry-After``).
Каждый тест идёт в транзакции с откатом — seed не меняется.

