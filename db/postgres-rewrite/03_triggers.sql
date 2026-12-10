-- =============================================================================
--  ТОиР-Проф 2027 · База данных · Файл 3/6 — обязательные триггеры
--
--  Триггер №1  запрет изменения статуса списанного оборудования
--  Триггер №2  комплексная проверка дат заявки
--  Плюс служебные: updated_at и журнал изменений.
--
--  Дополнительные триггеры (нумерация заявок, история статусов, списание
--  со склада, занятость бригад) лежат в файле 04 и не обязательны.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 0. Текущий пользователь приложения для журнала изменений.
--    API передаёт его перед изменением данных:
--      SET LOCAL toir.current_user_id = '3';
--    Если настройка не задана, в журнал пишется NULL.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION app_current_user_id()
RETURNS bigint
LANGUAGE plpgsql
STABLE
AS $$
BEGIN
    RETURN NULLIF(current_setting('toir.current_user_id', true), '')::bigint;
EXCEPTION WHEN OTHERS THEN
    RETURN NULL;
END;
$$;

-- -----------------------------------------------------------------------------
-- Триггер №1. Запрет изменения статуса оборудования
-- с «выведено из эксплуатации» на любой другой.
--
-- Срабатывает только на UPDATE и только если статус действительно меняется:
-- исправное оборудование переводить между статусами можно.
--
-- Административное вмешательство на уровне СУБД: если сессия явно разрешила
-- реактивацию (SET toir.allow_reactivate = 'on'), проверка не блокирует.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION trg_equipment_status_guard()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF OLD.status = 'выведено из эксплуатации'
       AND NEW.status IS DISTINCT FROM OLD.status
       AND COALESCE(current_setting('toir.allow_reactivate', true), 'off') <> 'on' THEN

        RAISE EXCEPTION
            'Оборудование % уже выведено из эксплуатации: повторный ввод в эксплуатацию запрещён',
            OLD.inventory_number
            USING ERRCODE = 'check_violation';
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_equipment_status_guard ON equipment;
CREATE TRIGGER trg_equipment_status_guard
    BEFORE UPDATE ON equipment
    FOR EACH ROW
    EXECUTE FUNCTION trg_equipment_status_guard();

-- -----------------------------------------------------------------------------
-- Триггер №2. Комплексная проверка корректности дат заявки
-- при создании и обновлении.
--
-- Проверяются все четыре правила задания:
--   1) дата создания не позже текущей даты;
--   2) плановая дата начала не раньше даты создания;
--   3) фактическая дата начала не раньше даты создания;
--   4) фактическая дата окончания позже фактической даты начала.
-- При нарушении операция блокируется с понятным сообщением.
--
-- Хронологию плановых дат дополнительно страхует CHECK-ограничение
-- ck_work_orders_planned_dates в схеме.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION trg_work_order_dates_guard()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.created_date > CURRENT_DATE THEN
        RAISE EXCEPTION
            'Дата создания заявки (%) не может быть позже текущей даты (%)',
            NEW.created_date, CURRENT_DATE
            USING ERRCODE = 'check_violation';
    END IF;

    IF NEW.planned_start_date < NEW.created_date THEN
        RAISE EXCEPTION
            'Плановая дата начала (%) не может быть раньше даты создания заявки (%)',
            NEW.planned_start_date, NEW.created_date
            USING ERRCODE = 'check_violation';
    END IF;

    IF NEW.actual_start_date IS NOT NULL AND NEW.actual_start_date < NEW.created_date THEN
        RAISE EXCEPTION
            'Фактическая дата начала (%) не может быть раньше даты создания заявки (%)',
            NEW.actual_start_date, NEW.created_date
            USING ERRCODE = 'check_violation';
    END IF;

    IF NEW.actual_end_date IS NOT NULL THEN
        IF NEW.actual_start_date IS NULL THEN
            RAISE EXCEPTION
                'Указана фактическая дата окончания (%) без фактической даты начала',
                NEW.actual_end_date
                USING ERRCODE = 'check_violation';
        END IF;

        IF NEW.actual_end_date <= NEW.actual_start_date THEN
            RAISE EXCEPTION
                'Фактическая дата окончания (%) должна быть позже фактической даты начала (%)',
                NEW.actual_end_date, NEW.actual_start_date
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_work_order_dates_guard ON work_orders;
CREATE TRIGGER trg_work_order_dates_guard
    BEFORE INSERT OR UPDATE ON work_orders
    FOR EACH ROW
    EXECUTE FUNCTION trg_work_order_dates_guard();

-- -----------------------------------------------------------------------------
-- Служебный триггер: обновление отметки updated_at.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION trg_set_updated_at()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_users_updated_at ON users;
CREATE TRIGGER trg_users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();

DROP TRIGGER IF EXISTS trg_equipment_updated_at ON equipment;
CREATE TRIGGER trg_equipment_updated_at
    BEFORE UPDATE ON equipment
    FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();

DROP TRIGGER IF EXISTS trg_materials_updated_at ON materials;
CREATE TRIGGER trg_materials_updated_at
    BEFORE UPDATE ON materials
    FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();

DROP TRIGGER IF EXISTS trg_work_orders_updated_at ON work_orders;
CREATE TRIGGER trg_work_orders_updated_at
    BEFORE UPDATE ON work_orders
    FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();

DROP TRIGGER IF EXISTS trg_maintenance_schedule_updated_at ON maintenance_schedule;
CREATE TRIGGER trg_maintenance_schedule_updated_at
    BEFORE UPDATE ON maintenance_schedule
    FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();

-- -----------------------------------------------------------------------------
-- Служебный триггер: журнал изменений (audit_log).
-- Пишет операцию, идентификатор строки и состояния до/после в jsonb.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION trg_audit()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_user_id bigint := app_current_user_id();
BEGIN
    IF TG_OP = 'DELETE' THEN
        INSERT INTO audit_log (table_name, operation, row_id, old_data, new_data, changed_by_user_id)
        VALUES (TG_TABLE_NAME, TG_OP, OLD.id, to_jsonb(OLD), NULL, v_user_id);
        RETURN OLD;
    END IF;

    IF TG_OP = 'UPDATE' THEN
        INSERT INTO audit_log (table_name, operation, row_id, old_data, new_data, changed_by_user_id)
        VALUES (TG_TABLE_NAME, TG_OP, NEW.id, to_jsonb(OLD), to_jsonb(NEW), v_user_id);
        RETURN NEW;
    END IF;

    INSERT INTO audit_log (table_name, operation, row_id, old_data, new_data, changed_by_user_id)
    VALUES (TG_TABLE_NAME, TG_OP, NEW.id, NULL, to_jsonb(NEW), v_user_id);
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_audit_equipment ON equipment;
CREATE TRIGGER trg_audit_equipment
    AFTER INSERT OR UPDATE OR DELETE ON equipment
    FOR EACH ROW EXECUTE FUNCTION trg_audit();

DROP TRIGGER IF EXISTS trg_audit_work_orders ON work_orders;
CREATE TRIGGER trg_audit_work_orders
    AFTER INSERT OR UPDATE OR DELETE ON work_orders
    FOR EACH ROW EXECUTE FUNCTION trg_audit();

DROP TRIGGER IF EXISTS trg_audit_maintenance_schedule ON maintenance_schedule;
CREATE TRIGGER trg_audit_maintenance_schedule
    AFTER INSERT OR UPDATE OR DELETE ON maintenance_schedule
    FOR EACH ROW EXECUTE FUNCTION trg_audit();

DROP TRIGGER IF EXISTS trg_audit_materials ON materials;
CREATE TRIGGER trg_audit_materials
    AFTER INSERT OR UPDATE OR DELETE ON materials
    FOR EACH ROW EXECUTE FUNCTION trg_audit();

DROP TRIGGER IF EXISTS trg_audit_work_order_materials ON work_order_materials;
CREATE TRIGGER trg_audit_work_order_materials
    AFTER INSERT OR UPDATE OR DELETE ON work_order_materials
    FOR EACH ROW EXECUTE FUNCTION trg_audit();

DROP TRIGGER IF EXISTS trg_audit_users ON users;
CREATE TRIGGER trg_audit_users
    AFTER INSERT OR UPDATE OR DELETE ON users
    FOR EACH ROW EXECUTE FUNCTION trg_audit();
