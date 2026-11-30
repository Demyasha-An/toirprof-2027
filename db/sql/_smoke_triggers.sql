-- Проверка триггеров на живом PostgreSQL (одноразовый смоук-тест, всё откатывается).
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
        RAISE EXCEPTION 'FAIL | % | ждали %, получили %: %', p_label, p_code, SQLSTATE, SQLERRM;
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
INSERT INTO roles (code, name) VALUES ('admin', 'Администратор'), ('master', 'Мастер'), ('member', 'Член бригады');
INSERT INTO workshops (code, name) VALUES ('МСЦ', 'Механосборочный цех'), ('СТЦ', 'Станкостроительный цех');

INSERT INTO users (email, phone, last_name, first_name, password_hash, role_id, workshop_id, birth_date)
SELECT 'master@toirprof.ru', '+79001112233', 'Петров', 'Пётр', 'hash',
       (SELECT id FROM roles WHERE code = 'master'),
       (SELECT id FROM workshops WHERE code = 'МСЦ'),
       DATE '1985-06-15';

INSERT INTO users (email, phone, last_name, first_name, password_hash, role_id)
SELECT 'member@toirprof.ru', '+79004445566', 'Сидоров', 'Сидор', 'hash',
       (SELECT id FROM roles WHERE code = 'member');

INSERT INTO equipment (inventory_number, name, workshop_id, commission_date, start_date)
SELECT 'EQ-001', 'Токарный станок 16К20', (SELECT id FROM workshops WHERE code = 'МСЦ'),
       DATE '2020-01-15', DATE '2020-02-01';

INSERT INTO equipment (inventory_number, name, workshop_id, commission_date, start_date, status, decommission_date)
SELECT 'EQ-099', 'Старый пресс', (SELECT id FROM workshops WHERE code = 'МСЦ'),
       DATE '2010-01-01', DATE '2010-02-01', 'Выведено из эксплуатации', DATE '2024-12-31';

INSERT INTO crews (code, name, workshop_id) SELECT 'BR-01', 'Бригада №1', (SELECT id FROM workshops WHERE code = 'МСЦ');
INSERT INTO crews (code, name, workshop_id) SELECT 'BR-02', 'Бригада №2', (SELECT id FROM workshops WHERE code = 'МСЦ');

-- ============================================ Триггер 1: списанное оборудование
SELECT pg_temp.expect_fail($$
    UPDATE equipment SET status = 'В работе' WHERE inventory_number = 'EQ-099'
$$, '23514', 'триггер 1: смена статуса списанного оборудования запрещена');

SELECT pg_temp.expect_ok($$
    UPDATE equipment SET notes = 'Утилизирован, акт №14' WHERE inventory_number = 'EQ-099'
$$, 'триггер 1: изменение прочих полей списанного оборудования разрешено');

SELECT pg_temp.expect_ok($$
    UPDATE equipment SET status = 'В ремонте' WHERE inventory_number = 'EQ-001'
$$, 'триггер 1: исправное оборудование меняет статус свободно');

-- ============================================ Триггер 2: хронология дат заявки
SELECT pg_temp.expect_fail($$
    INSERT INTO work_orders (order_type, equipment_id, created_by, title, created_at)
    SELECT 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'master@toirprof.ru'), 'Из будущего',
           now() + interval '3 days'
$$, '23514', 'триггер 2: дата создания из будущего отклонена');

SELECT pg_temp.expect_fail($$
    INSERT INTO work_orders (order_type, equipment_id, created_by, title, planned_start, planned_end)
    SELECT 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'master@toirprof.ru'), 'План раньше создания',
           CURRENT_DATE - 5, CURRENT_DATE - 3
$$, '23514', 'триггер 2: плановое начало раньше создания отклонено');

SELECT pg_temp.expect_fail($$
    INSERT INTO work_orders (order_type, equipment_id, created_by, title, planned_start, planned_end)
    SELECT 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'master@toirprof.ru'), 'План задом наперёд',
           CURRENT_DATE + 5, CURRENT_DATE + 3
$$, '23514', 'триггер 2: плановое окончание раньше начала отклонено');

SELECT pg_temp.expect_fail($$
    INSERT INTO work_orders (order_type, equipment_id, created_by, title, actual_start, actual_end)
    SELECT 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'master@toirprof.ru'), 'Факт раньше создания',
           now() - interval '2 days', now() - interval '1 day'
$$, '23514', 'триггер 2: фактическое начало раньше создания отклонено');

SELECT pg_temp.expect_fail($$
    INSERT INTO work_orders (order_type, equipment_id, created_by, title, actual_start, actual_end)
    SELECT 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'master@toirprof.ru'), 'Факт задом наперёд',
           now(), now() - interval '1 hour'
$$, '23514', 'триггер 2: фактическое окончание раньше начала отклонено');

-- Обновление тоже проверяется (за INSERT-only снимают баллы).
INSERT INTO work_orders (order_type, equipment_id, created_by, title, planned_start, planned_end)
SELECT 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
       (SELECT id FROM users WHERE email = 'master@toirprof.ru'), 'Заявка для проверки UPDATE',
       CURRENT_DATE + 20, CURRENT_DATE + 22;

SELECT pg_temp.expect_fail($$
    UPDATE work_orders SET planned_start = CURRENT_DATE - 10, planned_end = CURRENT_DATE - 5
     WHERE title = 'Заявка для проверки UPDATE'
$$, '23514', 'триггер 2: проверка работает и на UPDATE');

-- ============================================ Триггер 3: номер заявки
SELECT pg_temp.expect_ok($$
    INSERT INTO work_orders (order_type, equipment_id, created_by, title, priority, planned_start, planned_end)
    SELECT 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'master@toirprof.ru'), 'Замена ремня', 'Средний',
           CURRENT_DATE + 2, CURRENT_DATE + 4
$$, 'триггер 3: заявка без номера принята');

DO $$
DECLARE v_number text;
BEGIN
    SELECT number INTO v_number FROM work_orders ORDER BY id LIMIT 1;
    IF v_number ~ '^Z-[0-9]{4}-[0-9]{4}$' THEN
        RAISE NOTICE 'PASS | триггер 3: номер сгенерирован по шаблону Z-YYYY-XXXX (%)', v_number;
    ELSE
        RAISE EXCEPTION 'FAIL | триггер 3: номер «%» не соответствует шаблону', v_number;
    END IF;
END $$;

DO $$
DECLARE v1 text; v2 text;
BEGIN
    INSERT INTO work_orders (order_type, equipment_id, created_by, title)
    SELECT 'Текущая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'master@toirprof.ru'), 'Вторая заявка';
    SELECT number INTO v2 FROM work_orders ORDER BY id DESC LIMIT 1;
    SELECT number INTO v1 FROM work_orders ORDER BY id ASC LIMIT 1;
    IF v2 > v1 THEN
        RAISE NOTICE 'PASS | триггер 3: нумерация последовательна (% → %)', v1, v2;
    ELSE
        RAISE EXCEPTION 'FAIL | триггер 3: нумерация не растёт (% → %)', v1, v2;
    END IF;
END $$;

-- ============================================ Триггер 4: история статусов
DO $$
DECLARE n integer; v_list text;
BEGIN
    SELECT count(*), string_agg(status, ' → ' ORDER BY changed_at, id)
      INTO n, v_list
      FROM equipment_status_history
     WHERE equipment_id = (SELECT id FROM equipment WHERE inventory_number = 'EQ-001');
    IF n >= 2 THEN
        RAISE NOTICE 'PASS | триггер 4: история статусов пишется (% записей: %)', n, v_list;
    ELSE
        RAISE EXCEPTION 'FAIL | триггер 4: в истории только % записей', n;
    END IF;
END $$;

-- ============================================ Триггер 5: дата рождения
SELECT pg_temp.expect_fail($$
    INSERT INTO users (email, phone, last_name, first_name, password_hash, role_id, birth_date)
    SELECT 'future@toirprof.ru', '+79007778899', 'Будущий', 'Гражданин', 'hash',
           (SELECT id FROM roles WHERE code = 'member'), CURRENT_DATE + 1
$$, '23514', 'триггер 5: дата рождения в будущем отклонена');

SELECT pg_temp.expect_fail($$
    INSERT INTO users (email, phone, last_name, first_name, password_hash, role_id, birth_date)
    SELECT 'young@toirprof.ru', '+79007778800', 'Юный', 'Работник', 'hash',
           (SELECT id FROM roles WHERE code = 'member'), CURRENT_DATE - interval '16 years'
$$, '23514', 'триггер 5: возраст меньше 18 лет отклонён');

SELECT pg_temp.expect_ok($$
    INSERT INTO users (email, phone, last_name, first_name, password_hash, role_id, birth_date)
    SELECT 'ok@toirprof.ru', '+79007778811', 'Нормальный', 'Работник', 'hash',
           (SELECT id FROM roles WHERE code = 'member'), DATE '1990-05-20'
$$, 'триггер 5: корректная дата рождения принята');

-- ============================================ Триггер 6: занятость бригады
SELECT pg_temp.expect_ok($$
    INSERT INTO work_orders (order_type, equipment_id, created_by, crew_id, title, planned_start, planned_end)
    SELECT 'Плановая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'master@toirprof.ru'),
           (SELECT id FROM crews WHERE code = 'BR-01'), 'ТО-1 по графику',
           CURRENT_DATE + 10, CURRENT_DATE + 12
$$, 'триггер 6: первая заявка бригаде назначена');

SELECT pg_temp.expect_fail($$
    INSERT INTO work_orders (order_type, equipment_id, created_by, crew_id, title, planned_start, planned_end)
    SELECT 'Плановая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'master@toirprof.ru'),
           (SELECT id FROM crews WHERE code = 'BR-01'), 'Вторая заявка той же бригаде',
           CURRENT_DATE + 11, CURRENT_DATE + 13
$$, '23514', 'триггер 6: пересечение периодов одной бригады отклонено');

SELECT pg_temp.expect_ok($$
    INSERT INTO work_orders (order_type, equipment_id, created_by, crew_id, title, planned_start, planned_end)
    SELECT 'Плановая', (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
           (SELECT id FROM users WHERE email = 'master@toirprof.ru'),
           (SELECT id FROM crews WHERE code = 'BR-02'), 'Другая бригада в те же дни',
           CURRENT_DATE + 11, CURRENT_DATE + 13
$$, 'триггер 6: другая бригада на те же даты назначается');

-- ============================================ Триггер 7: updated_at
DO $$
DECLARE t1 timestamptz; t2 timestamptz;
BEGIN
    SELECT updated_at INTO t1 FROM equipment WHERE inventory_number = 'EQ-001';
    PERFORM pg_sleep(0.01);
    UPDATE equipment SET notes = 'Плановый осмотр' WHERE inventory_number = 'EQ-001';
    SELECT updated_at INTO t2 FROM equipment WHERE inventory_number = 'EQ-001';
    IF t2 > t1 THEN
        RAISE NOTICE 'PASS | триггер 7: updated_at обновился автоматически';
    ELSE
        RAISE EXCEPTION 'FAIL | триггер 7: updated_at не изменился';
    END IF;
END $$;

-- ============================================ Триггер 8: аудит
DO $$
DECLARE n integer;
BEGIN
    SELECT count(*) INTO n FROM operation_log WHERE table_name = 'work_orders' AND operation = 'INSERT';
    IF n >= 3 THEN
        RAISE NOTICE 'PASS | триггер 8: журнал операций пишется (% записей INSERT по заявкам)', n;
    ELSE
        RAISE EXCEPTION 'FAIL | триггер 8: в журнале только % записей', n;
    END IF;
END $$;

DO $$
DECLARE n integer;
BEGIN
    SELECT count(*) INTO n FROM operation_log WHERE table_name = 'users';
    IF n = 0 THEN
        RAISE NOTICE 'PASS | триггер 8: таблица users не аудируется (хеш пароля не попадает в журнал)';
    ELSE
        RAISE EXCEPTION 'FAIL | триггер 8: в журнал попали % записей по users', n;
    END IF;
END $$;

-- ============================================ Триггер 9: переходы статусов заявки
SELECT pg_temp.expect_fail($$
    UPDATE work_orders SET status = 'Закрыта' WHERE title = 'Вторая заявка'
$$, '23514', 'триггер 9: «Создана» → «Закрыта» запрещён');

SELECT pg_temp.expect_ok($$
    UPDATE work_orders SET status = 'Назначена' WHERE title = 'Вторая заявка'
$$, 'триггер 9: «Создана» → «Назначена» разрешён');

SELECT pg_temp.expect_fail($$
    UPDATE work_orders SET status = 'Выполнена' WHERE title = 'Вторая заявка'
$$, '23514', 'триггер 9: «Назначена» → «Выполнена» минуя стадию запрещён');

SELECT pg_temp.expect_ok($$
    UPDATE work_orders SET status = 'В работе', actual_start = now()
     WHERE title = 'Вторая заявка'
$$, 'триггер 9: «Назначена» → «В работе» разрешён');

SELECT pg_temp.expect_fail($$
    UPDATE work_orders SET status = 'Отменена' WHERE title = 'Вторая заявка'
$$, '23514', 'триггер 9: отмена после фактического начала запрещена');

SELECT pg_temp.expect_ok($$
    UPDATE work_orders SET status = 'Выполнена', actual_end = now() + interval '1 hour'
     WHERE title = 'Вторая заявка'
$$, 'триггер 9: «В работе» → «Выполнена» разрешён');

SELECT pg_temp.expect_fail($$
    UPDATE work_orders SET status = 'Закрыта' WHERE title = 'Вторая заявка'
$$, '23514', 'триггер 9: закрытие без отчёта о работах запрещено');

SELECT pg_temp.expect_ok($$
    UPDATE work_orders SET status = 'Закрыта', completion_report = 'Заменён подшипник'
     WHERE title = 'Вторая заявка'
$$, 'триггер 9: закрытие с отчётом проходит');

SELECT pg_temp.expect_fail($$
    UPDATE work_orders SET status = 'В работе' WHERE title = 'Вторая заявка'
$$, '23514', 'триггер 9: «Закрыта» терминальна, переоткрытие запрещено');

-- ============================================ Триггеры 10-11: остаток склада
INSERT INTO materials (sku, name, unit, stock, min_stock, price)
VALUES ('M-900', 'Подшипник 6205', 'шт', 5, 1, 450.00);

SELECT pg_temp.expect_fail($$
    INSERT INTO work_order_materials (work_order_id, material_id, quantity, unit_price)
    SELECT wo.id, m.id, 6, 450.00 FROM work_orders wo, materials m
     WHERE wo.title = 'ТО-1 по графику' AND m.sku = 'M-900'
$$, '23514', 'триггер 10: списание больше остатка отклонено');

SELECT pg_temp.expect_ok($$
    INSERT INTO work_order_materials (work_order_id, material_id, quantity, unit_price)
    SELECT wo.id, m.id, 2, 450.00 FROM work_orders wo, materials m
     WHERE wo.title = 'ТО-1 по графику' AND m.sku = 'M-900'
$$, 'триггер 11: списание в пределах остатка принято');

DO $$
DECLARE v numeric;
BEGIN
    SELECT stock INTO v FROM materials WHERE sku = 'M-900';
    IF v = 3 THEN
        RAISE NOTICE 'PASS | триггер 11: остаток уменьшен 5 → 3';
    ELSE
        RAISE EXCEPTION 'FAIL | триггер 11: остаток %, ожидалось 3', v;
    END IF;
END $$;

SELECT pg_temp.expect_fail($$
    UPDATE work_order_materials SET quantity = 6
     WHERE material_id = (SELECT id FROM materials WHERE sku = 'M-900')
$$, '23514', 'триггер 10: увеличение количества сверх остатка отклонено');

SELECT pg_temp.expect_ok($$
    UPDATE work_order_materials SET quantity = 4
     WHERE material_id = (SELECT id FROM materials WHERE sku = 'M-900')
$$, 'триггер 11: увеличение количества в пределах остатка принято');

DO $$
DECLARE v numeric;
BEGIN
    SELECT stock INTO v FROM materials WHERE sku = 'M-900';
    IF v = 1 THEN
        RAISE NOTICE 'PASS | триггер 11: остаток пересчитан по разнице 3 → 1';
    ELSE
        RAISE EXCEPTION 'FAIL | триггер 11: остаток %, ожидалось 1', v;
    END IF;
END $$;

SELECT pg_temp.expect_ok($$
    DELETE FROM work_order_materials
     WHERE material_id = (SELECT id FROM materials WHERE sku = 'M-900')
$$, 'триггер 11: удаление списания разрешено');

DO $$
DECLARE v numeric;
BEGIN
    SELECT stock INTO v FROM materials WHERE sku = 'M-900';
    IF v = 5 THEN
        RAISE NOTICE 'PASS | триггер 11: удаление списания вернуло остаток 1 → 5';
    ELSE
        RAISE EXCEPTION 'FAIL | триггер 11: остаток после удаления %, ожидалось 5', v;
    END IF;
END $$;

-- ============================================ Триггер 12: деактивация вместо удаления
SELECT pg_temp.expect_fail($$
    DELETE FROM users WHERE email = 'member@toirprof.ru'
$$, '23514', 'триггер 12: физическое удаление пользователя запрещено');

SELECT pg_temp.expect_ok($$
    UPDATE users SET is_active = false WHERE email = 'member@toirprof.ru'
$$, 'триггер 12: деактивация пользователя проходит');

ROLLBACK;
