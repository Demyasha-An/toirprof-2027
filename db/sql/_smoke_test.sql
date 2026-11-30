-- Проверка ограничений схемы на живом PostgreSQL (одноразовый смоук-тест).
-- Все данные откатываются: скрипт ничего не оставляет в базе.
\set ON_ERROR_STOP on
\pset pager off
SET client_min_messages = notice;

BEGIN;

CREATE OR REPLACE FUNCTION pg_temp.expect_fail(p_sql text, p_code text, p_label text)
RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    BEGIN
        EXECUTE p_sql;
    EXCEPTION WHEN OTHERS THEN
        IF SQLSTATE = p_code THEN
            RAISE NOTICE 'PASS | %', p_label;
            RETURN;
        END IF;
        RAISE EXCEPTION 'FAIL | % | ждали SQLSTATE %, получили %: %',
            p_label, p_code, SQLSTATE, SQLERRM;
    END;
    RAISE EXCEPTION 'FAIL | % | операция не была отклонена', p_label;
END $$;

CREATE OR REPLACE FUNCTION pg_temp.expect_ok(p_sql text, p_label text)
RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    EXECUTE p_sql;
    RAISE NOTICE 'PASS | %', p_label;
END $$;

-- ---------------------------------------------------------------- базовые данные
INSERT INTO roles (code, name) VALUES ('admin', 'Администратор'), ('engineer', 'Инженер');
INSERT INTO workshops (code, name) VALUES ('МСЦ', 'Механосборочный цех');

SELECT pg_temp.expect_ok($$
    INSERT INTO users (email, phone, last_name, first_name, password_hash, role_id, workshop_id)
    SELECT 'ivanov@toirprof.ru', '+79001234567', 'Иванов', 'Иван', 'hash',
           (SELECT id FROM roles WHERE code = 'admin'),
           (SELECT id FROM workshops WHERE code = 'МСЦ')
$$, 'корректный пользователь принят');

-- ---------------------------------------------------------------- 1-4: UNIQUE
SELECT pg_temp.expect_fail($$
    INSERT INTO users (email, phone, last_name, first_name, password_hash, role_id)
    SELECT 'ivanov@toirprof.ru', '+79009999999', 'Петров', 'Пётр', 'hash',
           (SELECT id FROM roles WHERE code = 'engineer')
$$, '23505', 'UQ email: второй пользователь с тем же email отклонён');

SELECT pg_temp.expect_fail($$
    INSERT INTO users (email, phone, last_name, first_name, password_hash, role_id)
    SELECT 'petrov@toirprof.ru', '+79001234567', 'Петров', 'Пётр', 'hash',
           (SELECT id FROM roles WHERE code = 'engineer')
$$, '23505', 'UQ телефон: второй пользователь с тем же телефоном отклонён');

SELECT pg_temp.expect_ok($$
    INSERT INTO equipment (inventory_number, name, workshop_id, commission_date, start_date)
    SELECT 'EQ-001', 'Токарный станок', (SELECT id FROM workshops WHERE code = 'МСЦ'),
           DATE '2020-01-15', DATE '2020-02-01'
$$, 'корректная единица оборудования принята');

SELECT pg_temp.expect_fail($$
    INSERT INTO equipment (inventory_number, name, workshop_id, commission_date, start_date)
    SELECT 'EQ-001', 'Дубль', (SELECT id FROM workshops WHERE code = 'МСЦ'),
           DATE '2021-01-15', DATE '2021-02-01'
$$, '23505', 'UQ инвентарный номер: дубль отклонён');

-- ---------------------------------------------------------------- 5-9: CHECK оборудования
SELECT pg_temp.expect_fail($$
    INSERT INTO equipment (inventory_number, name, workshop_id, commission_date, start_date)
    SELECT 'EQ-002', 'Станок', (SELECT id FROM workshops WHERE code = 'МСЦ'),
           DATE '2021-05-01', DATE '2021-04-01'
$$, '23514', 'хронология: ввод в работу раньше ввода в эксплуатацию отклонён');

SELECT pg_temp.expect_fail($$
    INSERT INTO equipment (inventory_number, name, workshop_id, commission_date, start_date)
    SELECT 'EQ-003', 'Станок', (SELECT id FROM workshops WHERE code = 'МСЦ'),
           DATE '2020-01-01', CURRENT_DATE + 10
$$, '23514', 'хронология: ввод в работу из будущего отклонён');

SELECT pg_temp.expect_fail($$
    INSERT INTO equipment (inventory_number, name, workshop_id, commission_date, start_date, decommission_date)
    SELECT 'EQ-004', 'Станок', (SELECT id FROM workshops WHERE code = 'МСЦ'),
           DATE '2020-01-01', DATE '2020-02-01', DATE '2019-01-01'
$$, '23514', 'дата списания раньше ввода в эксплуатацию отклонена');

SELECT pg_temp.expect_fail($$
    INSERT INTO equipment (inventory_number, name, workshop_id, commission_date, start_date, status)
    SELECT 'EQ-005', 'Станок', (SELECT id FROM workshops WHERE code = 'МСЦ'),
           DATE '2020-01-01', DATE '2020-02-01', 'сломано'
$$, '23514', 'статус оборудования вне справочника отклонён');

SELECT pg_temp.expect_fail($$
    INSERT INTO equipment (inventory_number, name, workshop_id, commission_date, start_date, decommission_date)
    SELECT 'EQ-006', 'Станок', (SELECT id FROM workshops WHERE code = 'МСЦ'),
           DATE '2020-01-01', DATE '2020-02-01', DATE '2024-01-01'
$$, '23514', 'дата списания без статуса «Выведено из эксплуатации» отклонена');

-- ---------------------------------------------------------------- 10-13: заявки
SELECT pg_temp.expect_ok($$
    INSERT INTO work_orders (number, order_type, equipment_id, created_by, priority, status,
                             title, failure_reason, planned_start, planned_end, created_at)
    SELECT 'Z-2026-0001', 'Аварийная',
           (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'ivanov@toirprof.ru'),
           'Высокий', 'Создана', 'Замена подшипника', 'Износ подшипника шпинделя',
           DATE '2026-03-01', DATE '2026-03-05', TIMESTAMPTZ '2026-02-20 09:00+03'
$$, 'корректная заявка принята');

SELECT pg_temp.expect_fail($$
    INSERT INTO work_orders (number, order_type, equipment_id, created_by, title)
    SELECT 'Z-2026-0001', 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'ivanov@toirprof.ru'), 'Дубль номера'
$$, '23505', 'UQ номер заявки: дубль отклонён');

SELECT pg_temp.expect_fail($$
    INSERT INTO work_orders (number, order_type, equipment_id, created_by, title)
    SELECT 'X-2026-0003', 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'ivanov@toirprof.ru'), 'Кривой номер'
$$, '23514', 'формат номера заявки Z-YYYY-XXXX проверяется');

SELECT pg_temp.expect_fail($$
    INSERT INTO work_orders (number, order_type, equipment_id, created_by, priority, title)
    SELECT 'Z-2026-0004', 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'ivanov@toirprof.ru'), 'Срочно', 'Приоритет'
$$, '23514', 'приоритет вне справочника отклонён');

SELECT pg_temp.expect_fail($$
    INSERT INTO work_orders (number, order_type, equipment_id, created_by, status, title)
    SELECT 'Z-2026-0005', 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'ivanov@toirprof.ru'), 'В процессе', 'Статус'
$$, '23514', 'статус заявки вне справочника отклонён');

SELECT pg_temp.expect_fail($$
    INSERT INTO work_orders (number, order_type, equipment_id, created_by, title, planned_start, planned_end)
    SELECT 'Z-2026-0006', 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'ivanov@toirprof.ru'), 'Даты',
           DATE '2026-03-10', DATE '2026-03-01'
$$, '23514', 'плановые даты: окончание раньше начала отклонено');

SELECT pg_temp.expect_fail($$
    INSERT INTO work_orders (number, order_type, equipment_id, created_by, title, actual_start, actual_end)
    SELECT 'Z-2026-0007', 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'ivanov@toirprof.ru'), 'Факт',
           TIMESTAMPTZ '2026-03-10 10:00+03', TIMESTAMPTZ '2026-03-09 10:00+03'
$$, '23514', 'фактические даты: окончание раньше начала отклонено');

SELECT pg_temp.expect_fail($$
    INSERT INTO work_orders (number, order_type, equipment_id, created_by, title)
    SELECT 'Z-2026-0008', 'Аварийная', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'ivanov@toirprof.ru'), 'Без причины'
$$, '23514', 'аварийная заявка без причины отказа отклонена');

-- ---------------------------------------------------------------- 12-13: ON DELETE
SELECT pg_temp.expect_fail($$
    DELETE FROM equipment WHERE inventory_number = 'EQ-001'
$$, '23503', 'ON DELETE RESTRICT: оборудование с заявками удалить нельзя');

INSERT INTO materials (sku, name, unit, stock, price, supplier)
VALUES ('M-001', 'Подшипник 6205', 'шт', 10, 450.00, 'ООО «ЗИП-Сервис»');

INSERT INTO work_order_materials (work_order_id, material_id, quantity, unit_price)
SELECT wo.id, m.id, 2, 450.00
FROM work_orders wo, materials m
WHERE wo.number = 'Z-2026-0001' AND m.sku = 'M-001';

SELECT pg_temp.expect_ok($$
    DELETE FROM work_orders WHERE number = 'Z-2026-0001'
$$, 'заявка удалена (проверка каскада)');

DO $$
DECLARE n integer;
BEGIN
    SELECT count(*) INTO n FROM work_order_materials;
    IF n = 0 THEN
        RAISE NOTICE 'PASS | ON DELETE CASCADE: списания материалов удалены вместе с заявкой';
    ELSE
        RAISE EXCEPTION 'FAIL | ON DELETE CASCADE: осталось % строк списания', n;
    END IF;
END $$;

-- Стоимость считается сама, забыть пересчитать нельзя.
DO $$
DECLARE c numeric;
BEGIN
    INSERT INTO work_orders (number, order_type, equipment_id, created_by, title)
    SELECT 'Z-2026-0010', 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'ivanov@toirprof.ru'), 'Проверка cost';
    INSERT INTO work_order_materials (work_order_id, material_id, quantity, unit_price)
    SELECT wo.id, m.id, 3, 450.00 FROM work_orders wo, materials m
    WHERE wo.number = 'Z-2026-0010' AND m.sku = 'M-001';
    SELECT cost INTO c FROM work_order_materials ORDER BY id DESC LIMIT 1;
    IF c = 1350.00 THEN
        RAISE NOTICE 'PASS | GENERATED cost = quantity * unit_price (1350.00)';
    ELSE
        RAISE EXCEPTION 'FAIL | cost = %, ожидалось 1350.00', c;
    END IF;
END $$;

ROLLBACK;
