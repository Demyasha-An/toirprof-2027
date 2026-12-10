-- =============================================================================
--  ТОиР-Проф 2027 · База данных · Файл 6/6 — самопроверка
--
--  Скрипт ничего не меняет в рабочих данных: все проверки, которые что-то
--  пишут в базу, откатываются или удаляют за собой тестовые строки.
--  Результат печатается двумя запросами: подробный список и итог.
--
--  Запуск: psql -h 127.0.0.1 -U <user> -d <db> -f 06_verify.sql
-- =============================================================================

CREATE TEMP TABLE verify_result (
    id      serial PRIMARY KEY,
    block   text    NOT NULL,
    aspect  text    NOT NULL,
    ok      boolean NOT NULL,
    details text
);

CREATE TEMP TABLE verify_started_at (ts timestamptz NOT NULL DEFAULT now());
INSERT INTO verify_started_at DEFAULT VALUES;

-- Операция должна пройти без ошибок.
CREATE OR REPLACE FUNCTION pg_temp.check_ok(p_block text, p_aspect text, p_sql text)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    BEGIN
        EXECUTE p_sql;
    EXCEPTION WHEN OTHERS THEN
        INSERT INTO verify_result (block, aspect, ok, details)
        VALUES (p_block, p_aspect, false, 'ошибка: ' || SQLERRM);
        RETURN;
    END;

    INSERT INTO verify_result (block, aspect, ok, details)
    VALUES (p_block, p_aspect, true, 'операция выполнена без ошибок');
END;
$$;

-- Операция должна быть заблокирована.
CREATE OR REPLACE FUNCTION pg_temp.check_fail(p_block text, p_aspect text, p_sql text)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    BEGIN
        EXECUTE p_sql;
    EXCEPTION WHEN OTHERS THEN
        INSERT INTO verify_result (block, aspect, ok, details)
        VALUES (p_block, p_aspect, true, 'ожидаемая ошибка: ' || SQLERRM);
        RETURN;
    END;

    INSERT INTO verify_result (block, aspect, ok, details)
    VALUES (p_block, p_aspect, false, 'ошибка ожидалась, но операция прошла');
END;
$$;

-- Значение запроса должно совпасть с ожидаемым значением (второй запрос).
CREATE OR REPLACE FUNCTION pg_temp.check_value(
    p_block         text,
    p_aspect        text,
    p_actual_sql    text,
    p_expected_sql  text
)
RETURNS void
LANGUAGE plpgsql
AS $$
DECLARE
    v_actual   text;
    v_expected text;
BEGIN
    EXECUTE p_actual_sql   INTO v_actual;
    EXECUTE p_expected_sql INTO v_expected;

    INSERT INTO verify_result (block, aspect, ok, details)
    VALUES (p_block, p_aspect, v_actual IS NOT DISTINCT FROM v_expected,
            'получено: ' || COALESCE(v_actual, 'NULL')
            || ', ожидалось: ' || COALESCE(v_expected, 'NULL'));
END;
$$;

-- =============================================================================
-- Блок 1. Структура
-- =============================================================================
SELECT pg_temp.check_value(
    'Структура', 'Создано 14 таблиц',
    $q$SELECT count(*)::text
         FROM information_schema.tables
        WHERE table_schema = 'public' AND table_type = 'BASE TABLE'$q$,
    $q$SELECT '14'$q$);

SELECT pg_temp.check_value(
    'Структура', 'У каждой таблицы есть первичный ключ',
    $q$SELECT count(*)::text
         FROM information_schema.tables t
        WHERE t.table_schema = 'public' AND t.table_type = 'BASE TABLE'
          AND NOT EXISTS (
              SELECT 1 FROM information_schema.table_constraints c
               WHERE c.table_schema = t.table_schema
                 AND c.table_name = t.table_name
                 AND c.constraint_type = 'PRIMARY KEY')$q$,
    $q$SELECT '0'$q$);

SELECT pg_temp.check_value(
    'Структура', 'Все 8 обязательных сущностей наполнены данными',
    $q$SELECT count(*)::text
         FROM (VALUES
               ('workshops'),
               ('users'),
               ('crews'),
               ('equipment'),
               ('maintenance_types'),
               ('maintenance_schedule'),
               ('work_orders'),
               ('materials')
              ) AS s (table_name)
        WHERE (SELECT count(*) FROM workshops) > 0
          AND (SELECT count(*) FROM users) > 0
          AND (SELECT count(*) FROM crews) > 0
          AND (SELECT count(*) FROM equipment) > 0
          AND (SELECT count(*) FROM maintenance_types) > 0
          AND (SELECT count(*) FROM maintenance_schedule) > 0
          AND (SELECT count(*) FROM work_orders) > 0
          AND (SELECT count(*) FROM materials) > 0$q$,
    $q$SELECT '8'$q$);

-- =============================================================================
-- Блок 2. Ограничения целостности
-- =============================================================================
SELECT pg_temp.check_fail(
    'Ограничения', 'UNIQUE: инвентарный номер оборудования',
    $q$INSERT INTO equipment (inventory_number, name, workshop_id, commissioned_date)
       VALUES ('EQ-001', 'Дубликат инвентарного номера',
               (SELECT min(id) FROM workshops), DATE '2024-01-01')$q$);

SELECT pg_temp.check_fail(
    'Ограничения', 'CHECK: дата списания позже даты ввода в эксплуатацию',
    $q$INSERT INTO equipment (inventory_number, name, workshop_id, status,
                              commissioned_date, decommissioned_date)
       VALUES ('EQ-ТЕСТ-ДАТЫ', 'Проверка даты списания',
               (SELECT min(id) FROM workshops), 'выведено из эксплуатации',
               DATE '2024-01-01', DATE '2023-01-01')$q$);

SELECT pg_temp.check_fail(
    'Ограничения', 'CHECK: хронология плановых дат заявки',
    $q$INSERT INTO work_orders (number, equipment_id, created_by_user_id, title,
                                created_date, planned_start_date, planned_end_date)
       VALUES ('Z-ТЕСТ-ДАТЫ', (SELECT min(id) FROM equipment),
               (SELECT min(id) FROM users), 'Проверка плановых дат',
               DATE '2026-01-10', DATE '2026-01-12', DATE '2026-01-11')$q$);

SELECT pg_temp.check_fail(
    'Ограничения', 'NOT NULL: обязательные поля оборудования',
    $q$INSERT INTO equipment (inventory_number, workshop_id, commissioned_date)
       VALUES ('EQ-ТЕСТ-NULL', (SELECT min(id) FROM workshops), DATE '2024-01-01')$q$);

SELECT pg_temp.check_fail(
    'Ограничения', 'FOREIGN KEY: заявка на несуществующее оборудование',
    $q$INSERT INTO work_orders (number, equipment_id, created_by_user_id, title,
                                created_date, planned_start_date, planned_end_date)
       VALUES ('Z-ТЕСТ-FK', 999999, (SELECT min(id) FROM users), 'Проверка внешнего ключа',
               DATE '2026-01-10', DATE '2026-01-11', DATE '2026-01-12')$q$);

SELECT pg_temp.check_fail(
    'Ограничения', 'UNIQUE: номер заявки',
    $q$INSERT INTO work_orders (number, equipment_id, created_by_user_id, title,
                                created_date, planned_start_date, planned_end_date)
       VALUES ('Z-2026-0001', (SELECT min(id) FROM equipment),
               (SELECT min(id) FROM users), 'Дубликат номера',
               DATE '2026-01-10', DATE '2026-01-11', DATE '2026-01-12')$q$);

-- Каскадное удаление списанных материалов вместе с заявкой.
DO $$
DECLARE
    v_wo  bigint;
    v_wom bigint;
    v_cnt bigint;
BEGIN
    INSERT INTO work_orders (number, equipment_id, created_by_user_id, title,
                             created_date, planned_start_date, planned_end_date)
    VALUES ('Z-ТЕСТ-КАСКАД', (SELECT min(id) FROM equipment),
            (SELECT min(id) FROM users), 'Проверка каскадного удаления',
            CURRENT_DATE, CURRENT_DATE, CURRENT_DATE + 1)
    RETURNING id INTO v_wo;

    INSERT INTO work_order_materials (work_order_id, material_id, quantity, unit_price)
    VALUES (v_wo, (SELECT min(id) FROM materials), 1.000, 1.00)
    RETURNING id INTO v_wom;

    DELETE FROM work_orders WHERE id = v_wo;

    SELECT count(*) INTO v_cnt
      FROM work_order_materials
     WHERE id = v_wom;

    INSERT INTO verify_result (block, aspect, ok, details)
    VALUES ('Ограничения',
            'ON DELETE CASCADE: списания удаляются вместе с заявкой',
            v_cnt = 0,
            'осталось строк списания: ' || v_cnt);
END;
$$;

-- =============================================================================
-- Блок 3. Триггеры
-- =============================================================================

-- Триггер №1: списанное оборудование нельзя вернуть в работу.
DO $$
DECLARE
    v_eq bigint;
BEGIN
    INSERT INTO equipment (inventory_number, name, workshop_id, status,
                           commissioned_date, decommissioned_date)
    VALUES ('EQ-ТЕСТ-ТРИГ1', 'Проверка триггера №1',
            (SELECT min(id) FROM workshops), 'выведено из эксплуатации',
            DATE '2020-01-01', DATE '2021-01-01')
    RETURNING id INTO v_eq;

    BEGIN
        UPDATE equipment SET status = 'в работе' WHERE id = v_eq;

        INSERT INTO verify_result (block, aspect, ok, details)
        VALUES ('Триггеры', 'Триггер №1: запрет реактивации списанного оборудования',
                false, 'UPDATE прошёл — триггер не сработал');
    EXCEPTION WHEN OTHERS THEN
        INSERT INTO verify_result (block, aspect, ok, details)
        VALUES ('Триггеры', 'Триггер №1: запрет реактивации списанного оборудования',
                true, SQLERRM);
    END;

    DELETE FROM equipment WHERE id = v_eq;
END;
$$;

-- Триггер №1 не должен мешать исправному оборудованию.
DO $$
DECLARE
    v_eq     bigint;
    v_status varchar(30);
BEGIN
    SELECT id, status INTO v_eq, v_status
      FROM equipment
     WHERE status = 'в работе'
     ORDER BY id
     LIMIT 1;

    BEGIN
        UPDATE equipment SET status = 'в простое' WHERE id = v_eq;
        UPDATE equipment SET status = v_status   WHERE id = v_eq;

        INSERT INTO verify_result (block, aspect, ok, details)
        VALUES ('Триггеры', 'Триггер №1: исправное оборудование меняет статус',
                true, 'переход выполнен и возвращён обратно');
    EXCEPTION WHEN OTHERS THEN
        INSERT INTO verify_result (block, aspect, ok, details)
        VALUES ('Триггеры', 'Триггер №1: исправное оборудование меняет статус',
                false, SQLERRM);
    END;
END;
$$;

-- Триггер №2: четыре правила дат заявки.
SELECT pg_temp.check_fail(
    'Триггеры', 'Триггер №2: дата создания не из будущего',
    $q$INSERT INTO work_orders (number, equipment_id, created_by_user_id, title,
                                created_date, planned_start_date, planned_end_date)
       VALUES ('Z-ТЕСТ-БУДУЩЕЕ', (SELECT min(id) FROM equipment),
               (SELECT min(id) FROM users), 'Проверка даты из будущего',
               CURRENT_DATE + 1, CURRENT_DATE + 1, CURRENT_DATE + 2)$q$);

SELECT pg_temp.check_fail(
    'Триггеры', 'Триггер №2: плановая дата начала раньше даты создания',
    $q$INSERT INTO work_orders (number, equipment_id, created_by_user_id, title,
                                created_date, planned_start_date, planned_end_date)
       VALUES ('Z-ТЕСТ-ПЛАН', (SELECT min(id) FROM equipment),
               (SELECT min(id) FROM users), 'Проверка плановой даты',
               CURRENT_DATE, CURRENT_DATE - 1, CURRENT_DATE + 1)$q$);

SELECT pg_temp.check_fail(
    'Триггеры', 'Триггер №2: фактическая дата начала раньше даты создания',
    $q$INSERT INTO work_orders (number, equipment_id, created_by_user_id, title,
                                created_date, planned_start_date, planned_end_date,
                                actual_start_date)
       VALUES ('Z-ТЕСТ-ФАКТ', (SELECT min(id) FROM equipment),
               (SELECT min(id) FROM users), 'Проверка фактической даты',
               CURRENT_DATE, CURRENT_DATE, CURRENT_DATE + 1, CURRENT_DATE - 1)$q$);

SELECT pg_temp.check_fail(
    'Триггеры', 'Триггер №2: фактическое окончание не позже фактического начала',
    $q$INSERT INTO work_orders (number, equipment_id, created_by_user_id, title,
                                created_date, planned_start_date, planned_end_date,
                                actual_start_date, actual_end_date)
       VALUES ('Z-ТЕСТ-ОКОНЧ', (SELECT min(id) FROM equipment),
               (SELECT min(id) FROM users), 'Проверка даты окончания',
               CURRENT_DATE - 5, CURRENT_DATE - 5, CURRENT_DATE - 3,
               CURRENT_DATE - 5, CURRENT_DATE - 5)$q$);

-- =============================================================================
-- Блок 4. Хранимые функции и процедура
-- =============================================================================

-- Функция №1: изолированное оборудование и одна заявка на 2 суток = 48 часов.
DO $$
DECLARE
    v_eq     bigint;
    v_wo     bigint;
    v_hours  numeric(10,2);
BEGIN
    INSERT INTO equipment (inventory_number, name, workshop_id, commissioned_date)
    VALUES ('EQ-ТЕСТ-ФУНК1', 'Проверка функции №1',
            (SELECT min(id) FROM workshops), DATE '2024-01-01')
    RETURNING id INTO v_eq;

    INSERT INTO work_orders (number, equipment_id, created_by_user_id, status, title,
                             created_date, planned_start_date, planned_end_date,
                             actual_start_date, actual_end_date)
    VALUES ('Z-ТЕСТ-ФУНК1', v_eq, (SELECT min(id) FROM users), 'выполнена',
            'Проверка расчёта простоя',
            CURRENT_DATE - 10, CURRENT_DATE - 10, CURRENT_DATE - 8,
            CURRENT_DATE - 10, CURRENT_DATE - 8)
    RETURNING id INTO v_wo;

    v_hours := get_downtime_hours(v_eq, CURRENT_DATE - 10, CURRENT_DATE - 8);

    INSERT INTO verify_result (block, aspect, ok, details)
    VALUES ('Функции', 'Функция №1: время простоя за период',
            v_hours = 48.00, 'получено часов: ' || v_hours || ', ожидалось: 48.00');

    DELETE FROM work_orders WHERE id = v_wo;
    DELETE FROM equipment   WHERE id = v_eq;
END;
$$;

-- Функция №2: с историей ТО и без истории ТО.
DO $$
DECLARE
    v_eq      bigint;
    v_type_id bigint;
    v_date    date;
BEGIN
    SELECT id INTO v_type_id FROM maintenance_types WHERE code = 'TO-1';

    -- а) оборудование с историей выполненных ТО
    INSERT INTO equipment (inventory_number, name, workshop_id, commissioned_date)
    VALUES ('EQ-ТЕСТ-ФУНК2А', 'Проверка функции №2 с историей',
            (SELECT min(id) FROM workshops), DATE '2024-01-01')
    RETURNING id INTO v_eq;

    INSERT INTO maintenance_schedule
        (equipment_id, maintenance_type_id, planned_date, status, completed_date)
    VALUES (v_eq, v_type_id, DATE '2026-01-01', 'выполнено', DATE '2026-01-05');

    v_date := get_next_maintenance_date(v_eq, v_type_id);

    INSERT INTO verify_result (block, aspect, ok, details)
    VALUES ('Функции', 'Функция №2: следующая дата ТО при наличии истории',
            v_date = DATE '2026-02-04',
            'получено: ' || COALESCE(v_date::text, 'NULL') || ', ожидалось: 2026-02-04');

    DELETE FROM equipment WHERE id = v_eq;

    -- б) оборудование без единого ТО — база расчёта = дата ввода в эксплуатацию
    INSERT INTO equipment (inventory_number, name, workshop_id, commissioned_date)
    VALUES ('EQ-ТЕСТ-ФУНК2Б', 'Проверка функции №2 без истории',
            (SELECT min(id) FROM workshops), DATE '2024-01-01')
    RETURNING id INTO v_eq;

    v_date := get_next_maintenance_date(v_eq, v_type_id);

    INSERT INTO verify_result (block, aspect, ok, details)
    VALUES ('Функции', 'Функция №2: следующая дата ТО без истории',
            v_date = DATE '2024-01-31',
            'получено: ' || COALESCE(v_date::text, 'NULL') || ', ожидалось: 2024-01-31');

    DELETE FROM equipment WHERE id = v_eq;
END;
$$;

-- Процедура №3: отчёт по цеху.
SELECT pg_temp.check_value(
    'Функции', 'Процедура №3: отчёт по цеху возвращает строку',
    $q$SELECT count(*)::text
         FROM generate_workshop_report(
                  (SELECT min(id) FROM workshops),
                  CURRENT_DATE - 365, CURRENT_DATE)$q$,
    $q$SELECT '1'$q$);

SELECT pg_temp.check_value(
    'Функции', 'Процедура №3: количество оборудования в отчёте совпадает с таблицей',
    $q$SELECT equipment_total::text
         FROM generate_workshop_report(
                  (SELECT min(id) FROM workshops),
                  CURRENT_DATE - 365, CURRENT_DATE)$q$,
    $q$SELECT count(*)::text
         FROM equipment
        WHERE workshop_id = (SELECT min(id) FROM workshops)$q$);

SELECT pg_temp.check_value(
    'Функции', 'Процедура №3: сумма статусов равна общему количеству оборудования',
    $q$SELECT (equipment_in_work + equipment_in_repair + equipment_idle
               + equipment_decommissioned)::text
         FROM generate_workshop_report(
                  (SELECT min(id) FROM workshops),
                  CURRENT_DATE - 365, CURRENT_DATE)$q$,
    $q$SELECT count(*)::text
         FROM equipment
        WHERE workshop_id = (SELECT min(id) FROM workshops)$q$);

-- =============================================================================
-- Блок 5. Данные
-- =============================================================================
DO $$
DECLARE
    v_table text;
    v_cnt   bigint;
BEGIN
    FOREACH v_table IN ARRAY ARRAY[
        'roles', 'workshops', 'users', 'crews', 'crew_members',
        'equipment', 'maintenance_types', 'materials',
        'work_orders', 'work_order_materials', 'maintenance_schedule'
    ]
    LOOP
        EXECUTE format('SELECT count(*) FROM %I', v_table) INTO v_cnt;

        INSERT INTO verify_result (block, aspect, ok, details)
        VALUES ('Данные', 'Таблица ' || v_table || ' наполнена', v_cnt > 0,
                'строк: ' || v_cnt);
    END LOOP;
END;
$$;

SELECT pg_temp.check_value(
    'Данные', 'График ТО на 2027 год содержит 18 записей',
    $q$SELECT count(*)::text
         FROM maintenance_schedule
        WHERE planned_date >= DATE '2027-01-01'$q$,
    $q$SELECT '18'$q$);

-- =============================================================================
-- Очистка журнала от записей, созданных проверками
-- =============================================================================
DELETE FROM audit_log
 WHERE changed_at >= (SELECT ts FROM verify_started_at)
   AND table_name IN ('equipment', 'work_orders', 'work_order_materials',
                      'materials', 'maintenance_schedule', 'users');

-- =============================================================================
-- Отчёт
-- =============================================================================
SELECT block, aspect, ok, details
  FROM verify_result
 ORDER BY id;

SELECT count(*)                                    AS total,
       count(*) FILTER (WHERE ok)                  AS passed,
       count(*) FILTER (WHERE NOT ok)              AS failed
  FROM verify_result;
