-- =============================================================================
--  ТОиР-Проф — проверка соответствия критериям оценки
--  Применять ПОСЛЕ 01_schema.sql, 02_functions.sql, 03_triggers.sql, 04_seed.sql:
--      psql -f 05_verify.sql
--
--  Скрипт повторяет проверки, которые выполняет эксперт, и печатает
--  PASS/FAIL по каждому аспекту. Это одновременно:
--    * самопроверка перед сдачей;
--    * демонстрация: можно запустить при экспертах и показать результат.
--
--  54 проверки в четырёх блоках:
--    Б.1  — 13 ограничений, 2 триггера, 3 функции (34 проверки);
--    А.4  — сущности, PK, поля, наполнение (4 проверки);
--    ТЗ   — «прочие ограничения» из задания сессии: переходы статусов,
--           остаток склада, деактивация пользователя (16 проверок).
--
--  Все изменения откатываются (ROLLBACK в конце) — скрипт можно запускать
--  многократно, база остаётся в состоянии после seed.
-- =============================================================================

\set ON_ERROR_STOP on
\pset pager off
\set QUIET on
SET client_min_messages = notice;

BEGIN;

CREATE TEMP TABLE _verify_results (
    n      serial,
    block  text,
    aspect text,
    status text,
    detail text
);

-- Проверка «операция должна быть отклонена с кодом p_code».
CREATE OR REPLACE FUNCTION pg_temp.chk_fail(p_sql text, p_code text,
                                           p_block text, p_aspect text)
RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    BEGIN
        EXECUTE p_sql;
    EXCEPTION WHEN OTHERS THEN
        IF SQLSTATE = p_code THEN
            INSERT INTO _verify_results (block, aspect, status, detail)
            VALUES (p_block, p_aspect, 'PASS', 'операция отклонена (' || SQLSTATE || ')');
            RETURN;
        END IF;
        INSERT INTO _verify_results (block, aspect, status, detail)
        VALUES (p_block, p_aspect, 'FAIL',
                'ждали ' || p_code || ', получили ' || SQLSTATE || ': ' || SQLERRM);
        RETURN;
    END;
    INSERT INTO _verify_results (block, aspect, status, detail)
    VALUES (p_block, p_aspect, 'FAIL', 'операция не была отклонена');
END $$;

-- Проверка «операция должна пройти».
CREATE OR REPLACE FUNCTION pg_temp.chk_ok(p_sql text, p_block text, p_aspect text)
RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    EXECUTE p_sql;
    INSERT INTO _verify_results (block, aspect, status, detail)
    VALUES (p_block, p_aspect, 'PASS', 'операция выполнена');
EXCEPTION WHEN OTHERS THEN
    INSERT INTO _verify_results (block, aspect, status, detail)
    VALUES (p_block, p_aspect, 'FAIL', SQLSTATE || ': ' || SQLERRM);
END $$;

-- Проверка произвольного утверждения.
CREATE OR REPLACE FUNCTION pg_temp.chk(p_ok boolean, p_block text, p_aspect text,
                                       p_detail text DEFAULT NULL)
RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO _verify_results (block, aspect, status, detail)
    VALUES (p_block, p_aspect, CASE WHEN p_ok THEN 'PASS' ELSE 'FAIL' END, p_detail);
END $$;

-- =============================================================================
--  БЛОК 1. Ограничения целостности (критерий Б.1, 13 аспектов × 0,20)
-- =============================================================================

-- 1. UNIQUE инвентарного номера
DO $do$
BEGIN
PERFORM pg_temp.chk_fail($$
    INSERT INTO equipment (inventory_number, name, workshop_id, commission_date, start_date)
    SELECT 'EQ-001', 'Дубль', (SELECT id FROM workshops WHERE code = 'МСЦ'),
           DATE '2020-01-01', DATE '2020-01-02'
$$, '23505', 'Б.1', 'UNIQUE инвентарного номера');

-- 2. UNIQUE номера заявки
PERFORM pg_temp.chk_fail($$
    INSERT INTO work_orders (number, order_type, equipment_id, created_by, title)
    SELECT 'Z-2026-0001', 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'ivanov@pmz.ru'), 'Дубль номера'
$$, '23505', 'Б.1', 'UNIQUE номера заявки');

-- 2a. Формат номера заявки Z-ГГГГ-НННН
PERFORM pg_temp.chk_fail($$
    INSERT INTO work_orders (number, order_type, equipment_id, created_by, title)
    SELECT 'X-2026-0003', 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'ivanov@pmz.ru'), 'Кривой номер'
$$, '23514', 'Б.1', 'CHECK формата номера заявки Z-ГГГГ-НННН');

-- 2b. Номер генерируется автоматически, если не задан
PERFORM pg_temp.chk_ok($$
    INSERT INTO work_orders (order_type, equipment_id, created_by, title)
    SELECT 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'ivanov@pmz.ru'), 'Заявка без номера'
$$, 'Б.1', 'Автогенерация номера заявки');

-- 3. UNIQUE email
PERFORM pg_temp.chk_fail($$
    INSERT INTO users (email, phone, last_name, first_name, password_hash, role_id)
    SELECT 'ivanov@pmz.ru', '+79009990001', 'Дубль', 'Email', 'hash',
           (SELECT id FROM roles WHERE code = 'master')
$$, '23505', 'Б.1', 'UNIQUE email пользователя');

-- 4. UNIQUE телефона
PERFORM pg_temp.chk_fail($$
    INSERT INTO users (email, phone, last_name, first_name, password_hash, role_id)
    SELECT 'unique-phone@pmz.ru', '+79001000005', 'Дубль', 'Телефон', 'hash',
           (SELECT id FROM roles WHERE code = 'master')
$$, '23505', 'Б.1', 'UNIQUE телефона пользователя');

-- 5. Хронология ввода оборудования в эксплуатацию
PERFORM pg_temp.chk_fail($$
    INSERT INTO equipment (inventory_number, name, workshop_id, commission_date, start_date)
    SELECT 'EQ-T01', 'Проверка', (SELECT id FROM workshops WHERE code = 'МСЦ'),
           DATE '2021-05-01', DATE '2021-04-01'
$$, '23514', 'Б.1', 'CHECK хронология ввода оборудования');

PERFORM pg_temp.chk_fail($$
    INSERT INTO equipment (inventory_number, name, workshop_id, commission_date, start_date)
    SELECT 'EQ-T02', 'Проверка', (SELECT id FROM workshops WHERE code = 'МСЦ'),
           DATE '2020-01-01', CURRENT_DATE + 30
$$, '23514', 'Б.1', 'CHECK ввод в работу не из будущего');

-- 6. Дата списания
PERFORM pg_temp.chk_fail($$
    INSERT INTO equipment (inventory_number, name, workshop_id, commission_date, start_date, decommission_date)
    SELECT 'EQ-T03', 'Проверка', (SELECT id FROM workshops WHERE code = 'МСЦ'),
           DATE '2020-01-01', DATE '2020-02-01', DATE '2019-06-01'
$$, '23514', 'Б.1', 'CHECK дата списания позже ввода в эксплуатацию');

-- 7. Плановые даты заявки
PERFORM pg_temp.chk_fail($$
    INSERT INTO work_orders (order_type, equipment_id, created_by, title, planned_start, planned_end)
    SELECT 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'ivanov@pmz.ru'), 'Проверка',
           CURRENT_DATE + 10, CURRENT_DATE + 5
$$, '23514', 'Б.1', 'CHECK плановые даты заявки');

-- 8. Фактические даты заявки
PERFORM pg_temp.chk_fail($$
    INSERT INTO work_orders (order_type, equipment_id, created_by, title, actual_start, actual_end)
    SELECT 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'ivanov@pmz.ru'), 'Проверка',
           now(), now() - interval '2 hours'
$$, '23514', 'Б.1', 'CHECK фактические даты заявки');

-- 9. Статус оборудования
PERFORM pg_temp.chk_fail($$
    INSERT INTO equipment (inventory_number, name, workshop_id, commission_date, start_date, status)
    SELECT 'EQ-T04', 'Проверка', (SELECT id FROM workshops WHERE code = 'МСЦ'),
           DATE '2020-01-01', DATE '2020-02-01', 'сломано'
$$, '23514', 'Б.1', 'CHECK статус оборудования');

-- 10. Статус заявки
PERFORM pg_temp.chk_fail($$
    INSERT INTO work_orders (order_type, equipment_id, created_by, status, title)
    SELECT 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'ivanov@pmz.ru'), 'В процессе', 'Проверка'
$$, '23514', 'Б.1', 'CHECK статус заявки');

-- 11. Приоритет заявки
PERFORM pg_temp.chk_fail($$
    INSERT INTO work_orders (order_type, equipment_id, created_by, priority, title)
    SELECT 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'ivanov@pmz.ru'), 'Срочно', 'Проверка'
$$, '23514', 'Б.1', 'CHECK приоритет заявки');

-- 12. ON DELETE RESTRICT — оборудование с заявками не удаляется
PERFORM pg_temp.chk_fail($$
    DELETE FROM equipment WHERE inventory_number = 'EQ-001'
$$, '23503', 'Б.1', 'ON DELETE RESTRICT для оборудования');

-- 13. ON DELETE CASCADE — списания уходят вместе с заявкой
PERFORM pg_temp.chk_ok($$
    INSERT INTO work_orders (order_type, equipment_id, created_by, title, planned_start, planned_end)
    SELECT 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-003'),
           (SELECT id FROM users WHERE email = 'ivanov@pmz.ru'), 'Заявка для проверки каскада',
           CURRENT_DATE + 40, CURRENT_DATE + 41
$$, 'Б.1', 'ON DELETE CASCADE: подготовка заявки');

PERFORM pg_temp.chk_ok($$
    INSERT INTO work_order_materials (work_order_id, material_id, quantity, unit_price)
    SELECT wo.id, m.id, 1, m.price
      FROM work_orders wo, materials m
     WHERE wo.title = 'Заявка для проверки каскада' AND m.sku = 'М-001'
$$, 'Б.1', 'ON DELETE CASCADE: подготовка списания');

PERFORM pg_temp.chk_ok($$
    DELETE FROM work_orders WHERE title = 'Заявка для проверки каскада'
$$, 'Б.1', 'ON DELETE CASCADE: удаление заявки');

PERFORM pg_temp.chk(
    (SELECT count(*) FROM work_order_materials wom
      JOIN work_orders wo ON wo.id = wom.work_order_id
     WHERE wo.title = 'Заявка для проверки каскада') = 0,
    'Б.1', 'ON DELETE CASCADE для списаний материалов',
    'строки списания удалены вместе с заявкой');

-- =============================================================================
--  БЛОК 2. Триггеры (критерий Б.1, 2 × 0,50)
-- =============================================================================

-- Триггер 1: запрет смены статуса выведенного из эксплуатации
PERFORM pg_temp.chk_fail($$
    UPDATE equipment SET status = 'В работе' WHERE inventory_number = 'EQ-016'
$$, '23514', 'Б.1', 'Триггер 1: смена статуса списанного оборудования запрещена');

PERFORM pg_temp.chk_ok($$
    UPDATE equipment SET notes = COALESCE(notes, '') || ' Проверено.' WHERE inventory_number = 'EQ-016'
$$, 'Б.1', 'Триггер 1: прочие поля списанного оборудования меняются');

PERFORM pg_temp.chk_ok($$
    UPDATE equipment SET status = 'В работе' WHERE inventory_number = 'EQ-004'
$$, 'Б.1', 'Триггер 1: исправное оборудование меняет статус');

-- Триггер 2: хронология дат заявки (INSERT и UPDATE)
PERFORM pg_temp.chk_fail($$
    INSERT INTO work_orders (order_type, equipment_id, created_by, title, created_at)
    SELECT 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'ivanov@pmz.ru'), 'Проверка', now() + interval '2 days'
$$, '23514', 'Б.1', 'Триггер 2: дата создания из будущего');

PERFORM pg_temp.chk_fail($$
    INSERT INTO work_orders (order_type, equipment_id, created_by, title, planned_start, planned_end)
    SELECT 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'ivanov@pmz.ru'), 'Проверка',
           CURRENT_DATE - 3, CURRENT_DATE - 1
$$, '23514', 'Б.1', 'Триггер 2: плановое начало раньше создания');

PERFORM pg_temp.chk_fail($$
    INSERT INTO work_orders (order_type, equipment_id, created_by, title, actual_start, actual_end)
    SELECT 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'ivanov@pmz.ru'), 'Проверка',
           now() - interval '2 days', now() - interval '1 day'
$$, '23514', 'Б.1', 'Триггер 2: фактическое начало раньше создания');

PERFORM pg_temp.chk_fail($$
    -- Даты привязаны к created_at самой заявки, а не к CURRENT_DATE:
    -- иначе тест перестаёт ловить нарушение, когда CURRENT_DATE уходит вперёд.
    UPDATE work_orders
       SET planned_start = created_at::date - 10,
           planned_end   = created_at::date - 5
     WHERE number = 'Z-2027-0006'
$$, '23514', 'Б.1', 'Триггер 2: проверка срабатывает на UPDATE');

-- =============================================================================
--  БЛОК 3. Функции и процедура (критерий Б.1, 3 × 0,50)
-- =============================================================================

-- Функция 1: простой за период, с фильтром по интервалу
PERFORM pg_temp.chk(
    calculate_downtime((SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
                       DATE '2026-03-01', DATE '2026-03-31') = 54.50,
    'Б.1', 'Функция 1: calculate_downtime за март 2026 = 54.50 ч',
    'заявка Z-2026-0001: 02.03 08:00 → 04.03 14:30');

PERFORM pg_temp.chk(
    calculate_downtime((SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
                       DATE '2026-03-03', DATE '2026-03-03') = 24.00,
    'Б.1', 'Функция 1: простой обрезается границами периода',
    'за один день 03.03 — 24.00 ч, а не 54.50 ч');

PERFORM pg_temp.chk(
    calculate_downtime((SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
                       DATE '2025-01-01', DATE '2025-12-31') = 0,
    'Б.1', 'Функция 1: вне периода простой = 0',
    '2025 год — заявок нет');

-- Функция 2: дата следующего ТО
PERFORM pg_temp.chk(
    get_next_maintenance_date((SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
                              (SELECT id FROM maintenance_types WHERE code = 'TO-1')) = DATE '2026-10-10',
    'Б.1', 'Функция 2: от последнего выполненного ТО',
    'последнее TO-1 10.09.2026 + 30 дней = 10.10.2026');

PERFORM pg_temp.chk(
    get_next_maintenance_date((SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
                              (SELECT id FROM maintenance_types WHERE code = 'TO-4')) = DATE '2019-03-15',
    'Б.1', 'Функция 2: fallback на дату ввода в эксплуатацию',
    'TO-4 не выполнялось: 15.03.2018 + 365 дней = 15.03.2019');

-- Функция 3: сводный отчёт по цеху — возвращает таблицу
PERFORM pg_temp.chk(
    (SELECT count(*) FROM generate_workshop_report(
        (SELECT id FROM workshops WHERE code = 'МСЦ'), DATE '2026-01-01', DATE '2026-12-31')) >= 15,
    'Б.1', 'Функция 3: отчёт возвращает таблицу, а не NOTICE',
    'строк в отчёте по МСЦ за 2026 год');

PERFORM pg_temp.chk(
    (SELECT count(DISTINCT section) FROM generate_workshop_report(
        (SELECT id FROM workshops WHERE code = 'МСЦ'), DATE '2026-01-01', DATE '2026-12-31')) >= 6,
    'Б.1', 'Функция 3: присутствуют все разделы отчёта',
    'парк, статусы, заявки, простой, причины отказов, материалы');

PERFORM pg_temp.chk(
    (SELECT count(*) FROM generate_workshop_report(
        (SELECT id FROM workshops WHERE code = 'МСЦ'), DATE '2026-01-01', DATE '2026-12-31')
      WHERE section = 'Материалы') <= 5,
    'Б.1', 'Функция 3: топ-5 материалов по расходу',
    'не больше пяти строк');

-- =============================================================================
--  БЛОК 4. Проектирование БД (критерий А.4) — то, что проверяется запросом
-- =============================================================================

PERFORM pg_temp.chk(
    (SELECT count(*) FROM information_schema.tables
      WHERE table_schema = 'public' AND table_type = 'BASE TABLE') >= 13,
    'А.4', 'Минимальный набор сущностей',
    (SELECT 'таблиц в схеме public: ' || count(*) FROM information_schema.tables
      WHERE table_schema = 'public' AND table_type = 'BASE TABLE'));

PERFORM pg_temp.chk(
    (SELECT count(*) FROM information_schema.tables t
      WHERE t.table_schema = 'public' AND t.table_type = 'BASE TABLE'
        AND NOT EXISTS (SELECT 1 FROM information_schema.table_constraints c
                         WHERE c.table_schema = 'public' AND c.table_name = t.table_name
                           AND c.constraint_type = 'PRIMARY KEY')) = 0,
    'А.4', 'Идентификатор (PK) есть в каждой таблице',
    (SELECT 'таблиц без первичного ключа: ' || count(*) FROM information_schema.tables t
      WHERE t.table_schema = 'public' AND t.table_type = 'BASE TABLE'
        AND NOT EXISTS (SELECT 1 FROM information_schema.table_constraints c
                         WHERE c.table_schema = 'public' AND c.table_name = t.table_name
                           AND c.constraint_type = 'PRIMARY KEY')));

PERFORM pg_temp.chk(
    (SELECT count(*) FROM information_schema.tables t
      WHERE t.table_schema = 'public' AND t.table_type = 'BASE TABLE'
        AND (SELECT count(*) FROM information_schema.columns c
              WHERE c.table_schema = 'public' AND c.table_name = t.table_name) = 0) = 0,
    'А.4', 'У каждой таблицы есть поля',
    'таблиц без полей нет');

-- Наполнение тестовыми данными: за каждую пустую таблицу снимают баллы.
DO $$
DECLARE
    r            record;
    n            bigint;
    empty_tables text := '';
BEGIN
    FOR r IN SELECT t.table_name
               FROM information_schema.tables t
              WHERE t.table_schema = 'public'
                AND t.table_type = 'BASE TABLE'
                -- Счётчик номеров — техническая таблица, она пуста законно.
                AND t.table_name <> 'work_order_counters'
    LOOP
        EXECUTE format('SELECT count(*) FROM public.%I', r.table_name) INTO n;
        IF n = 0 THEN
            empty_tables := empty_tables || r.table_name || ' ';
        END IF;
    END LOOP;

    INSERT INTO _verify_results (block, aspect, status, detail)
    VALUES ('А.4', 'Наполнение тестовыми данными',
            CASE WHEN empty_tables = '' THEN 'PASS' ELSE 'FAIL' END,
            CASE WHEN empty_tables = ''
                 THEN 'все таблицы содержат данные'
                 ELSE 'пустые таблицы: ' || empty_tables
            END);
END $$;

-- =============================================================================
--  БЛОК 5. Требования ТЗ вне критериев 2027 («прочие ограничения», G1–G3)
--
--  Этих аспектов нет в 13 ограничениях, но они прямо написаны в задании
--  сессии 1 и Приложении 6. Проверяются отдельным блоком, чтобы отличить
--  «соответствует критериям» от «соответствует заданию».
-- =============================================================================

-- G1. Последовательность статусов заявки.
-- Создана → Закрыта: переход через промежуточные стадии запрещён.
PERFORM pg_temp.chk_fail($$
    UPDATE work_orders SET status = 'Закрыта' WHERE number = 'Z-2027-0001'
$$, '23514', 'ТЗ', 'G1: «Создана» → «Закрыта» запрещён');

-- Создана → Назначена: последовательный переход разрешён.
PERFORM pg_temp.chk_ok($$
    UPDATE work_orders SET status = 'Назначена' WHERE number = 'Z-2027-0001'
$$, 'ТЗ', 'G1: «Создана» → «Назначена» разрешён');

-- Отмена заявки, по которой работы фактически начаты, запрещена.
PERFORM pg_temp.chk_fail($$
    UPDATE work_orders SET status = 'Отменена' WHERE number = 'Z-2026-0008'
$$, '23514', 'ТЗ', 'G1: отмена после фактического начала работ запрещена');

-- В работе → Выполнена: разрешено.
PERFORM pg_temp.chk_ok($$
    UPDATE work_orders SET status = 'Выполнена', actual_end = now()
     WHERE number = 'Z-2026-0008'
$$, 'ТЗ', 'G1: «В работе» → «Выполнена» разрешён');

-- Выполнена → Закрыта без отчёта о работах: запрещено.
PERFORM pg_temp.chk_fail($$
    UPDATE work_orders SET status = 'Закрыта' WHERE number = 'Z-2026-0008'
$$, '23514', 'ТЗ', 'G1: закрытие без отчёта о выполненных работах запрещено');

-- Закрыта — терминальный статус, переоткрыть заявку нельзя.
PERFORM pg_temp.chk_fail($$
    UPDATE work_orders SET status = 'В работе' WHERE number = 'Z-2026-0001'
$$, '23514', 'ТЗ', 'G1: «Закрыта» → «В работе» запрещён (терминальный статус)');

-- G2. Остаток склада при списании материалов.
-- Списать больше, чем есть, нельзя.
PERFORM pg_temp.chk_fail($$
    INSERT INTO work_order_materials (work_order_id, material_id, quantity, unit_price)
    SELECT wo.id, m.id, 11, m.price
      FROM work_orders wo, materials m
     WHERE wo.number = 'Z-2027-0002' AND m.sku = 'М-004'
$$, '23514', 'ТЗ', 'G2: списание больше остатка склада запрещено');

-- Запомнить остаток до списания.
PERFORM set_config('tz.stock_before',
                   (SELECT stock::text FROM materials WHERE sku = 'М-005'), true);

PERFORM pg_temp.chk_ok($$
    INSERT INTO work_order_materials (work_order_id, material_id, quantity, unit_price)
    SELECT wo.id, m.id, 2, m.price
      FROM work_orders wo, materials m
     WHERE wo.number = 'Z-2027-0002' AND m.sku = 'М-005'
$$, 'ТЗ', 'G2: списание в пределах остатка разрешено');

PERFORM pg_temp.chk(
    (SELECT stock FROM materials WHERE sku = 'М-005')
        = current_setting('tz.stock_before')::numeric - 2,
    'ТЗ', 'G2: списание уменьшает остаток на складе', 'остаток уменьшен на 2');

-- Удаление ошибочной строки списания возвращает материал на склад.
PERFORM pg_temp.chk_ok($$
    DELETE FROM work_order_materials
     WHERE work_order_id = (SELECT id FROM work_orders WHERE number = 'Z-2027-0002')
       AND material_id    = (SELECT id FROM materials WHERE sku = 'М-005')
$$, 'ТЗ', 'G2: удаление списания разрешено');

PERFORM pg_temp.chk(
    (SELECT stock FROM materials WHERE sku = 'М-005')
        = current_setting('tz.stock_before')::numeric,
    'ТЗ', 'G2: удаление списания возвращает остаток', 'остаток восстановлен');

-- Падение ниже min_stock — предупреждение, а не запрет: заказ оформляется,
-- а списание уже выполненных работ блокировать нельзя.
PERFORM pg_temp.chk_ok($$
    INSERT INTO work_order_materials (work_order_id, material_id, quantity, unit_price)
    SELECT wo.id, m.id, 12, m.price
      FROM work_orders wo, materials m
     WHERE wo.number = 'Z-2027-0002' AND m.sku = 'М-003'
$$, 'ТЗ', 'G2: списание ниже минимального остатка разрешено (WARNING, не ошибка)');

PERFORM pg_temp.chk(
    (SELECT stock FROM materials WHERE sku = 'М-003')
        < (SELECT min_stock FROM materials WHERE sku = 'М-003'),
    'ТЗ', 'G2: остаток ниже min_stock достижим', 'предупреждение о заказе выдано');

PERFORM pg_temp.chk_ok($$
    DELETE FROM work_order_materials
     WHERE work_order_id = (SELECT id FROM work_orders WHERE number = 'Z-2027-0002')
       AND material_id    = (SELECT id FROM materials WHERE sku = 'М-003')
$$, 'ТЗ', 'G2: очистка тестового списания');

-- G3. Пользователь деактивируется, а не удаляется.
PERFORM pg_temp.chk_fail($$
    DELETE FROM users WHERE email = 'ivanov@pmz.ru'
$$, '23514', 'ТЗ', 'G3: физическое удаление пользователя запрещено');

PERFORM pg_temp.chk_ok($$
    UPDATE users SET is_active = false WHERE email = 'ivanov@pmz.ru'
$$, 'ТЗ', 'G3: деактивация пользователя проходит');

-- =============================================================================
--  ИТОГ
-- =============================================================================

END $do$;

\set QUIET off

\echo ''
\echo '================= РЕЗУЛЬТАТЫ ПРОВЕРКИ ================='

SELECT block AS "Блок", aspect AS "Аспект", status AS "Итог", detail AS "Комментарий"
  FROM _verify_results
 ORDER BY n;

\echo ''
SELECT block AS "Блок",
       count(*) FILTER (WHERE status = 'PASS') AS "PASS",
       count(*) FILTER (WHERE status = 'FAIL') AS "FAIL",
       count(*) AS "Всего"
  FROM _verify_results
 GROUP BY block
 ORDER BY block;

\echo ''
SELECT CASE WHEN count(*) FILTER (WHERE status = 'FAIL') = 0
            THEN 'ИТОГО: все проверки пройдены'
            ELSE 'ИТОГО: есть расхождения, см. таблицу выше'
       END AS "Вердикт"
  FROM _verify_results;

ROLLBACK;

-- Изменения откатаны: база осталась в состоянии после 04_seed.sql.
