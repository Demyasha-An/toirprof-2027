-- =============================================================================
--  ТОиР-Проф 2027 · База данных · Файл 4/6 — дополнительные триггеры
--
--  Не входят в обязательный минимум задания, но закрывают типовые проверки
--  и делают базу пригодной для API. Применять после 03_triggers.sql
--  и до 05_seed.sql.
--
--  4.1 Автонумерация заявок
--  4.2 История статусов оборудования
--  4.3 История статусов заявок
--  4.4 Контроль остатка при списании материалов
--  4.5 Движение остатка при списании материалов
--  4.6 Занятость бригады в пересекающемся периоде
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 4.1 Автонумерация заявок: Z-<год>-<порядковый номер>.
--     Номер подставляется только если он не передан явно.
--     Последовательность стартует с 1000, чтобы не пересекаться с номерами
--     из тестовых данных.
-- -----------------------------------------------------------------------------
CREATE SEQUENCE IF NOT EXISTS seq_work_order_number START WITH 1000 INCREMENT BY 1;

CREATE OR REPLACE FUNCTION trg_work_order_number()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.number IS NULL OR btrim(NEW.number) = '' THEN
        NEW.number := 'Z-' || to_char(COALESCE(NEW.created_date, CURRENT_DATE), 'YYYY')
                      || '-' || lpad(nextval('seq_work_order_number')::text, 4, '0');
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_work_order_number ON work_orders;
CREATE TRIGGER trg_work_order_number
    BEFORE INSERT ON work_orders
    FOR EACH ROW EXECUTE FUNCTION trg_work_order_number();

-- -----------------------------------------------------------------------------
-- 4.2 История статусов оборудования: фиксируется создание карточки
--     и каждая смена статуса.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION trg_equipment_status_history()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_user_id bigint := app_current_user_id();
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO equipment_status_history
            (equipment_id, old_status, new_status, changed_by_user_id, reason)
        VALUES (NEW.id, NULL, NEW.status, v_user_id, 'Создание карточки оборудования');

    ELSIF NEW.status IS DISTINCT FROM OLD.status THEN
        INSERT INTO equipment_status_history
            (equipment_id, old_status, new_status, changed_by_user_id, reason)
        VALUES (NEW.id, OLD.status, NEW.status, v_user_id, NULL);
    END IF;

    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS trg_equipment_status_history ON equipment;
CREATE TRIGGER trg_equipment_status_history
    AFTER INSERT OR UPDATE OF status ON equipment
    FOR EACH ROW EXECUTE FUNCTION trg_equipment_status_history();

-- -----------------------------------------------------------------------------
-- 4.3 История статусов заявок.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION trg_work_order_status_history()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_user_id bigint := app_current_user_id();
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO work_order_status_history
            (work_order_id, old_status, new_status, changed_by_user_id, comment)
        VALUES (NEW.id, NULL, NEW.status, v_user_id, 'Создание заявки');

    ELSIF NEW.status IS DISTINCT FROM OLD.status THEN
        INSERT INTO work_order_status_history
            (work_order_id, old_status, new_status, changed_by_user_id, comment)
        VALUES (NEW.id, OLD.status, NEW.status, v_user_id, NULL);
    END IF;

    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS trg_work_order_status_history ON work_orders;
CREATE TRIGGER trg_work_order_status_history
    AFTER INSERT OR UPDATE OF status ON work_orders
    FOR EACH ROW EXECUTE FUNCTION trg_work_order_status_history();

-- -----------------------------------------------------------------------------
-- 4.4 Контроль остатка: нельзя списать больше, чем есть на складе.
--     Проверка идёт до изменения данных, поэтому остаток не уходит в минус.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION trg_wom_stock_check()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_stock   numeric(12,3);
    v_reserve numeric(12,3);
BEGIN
    SELECT m.stock_quantity INTO v_stock
      FROM materials m
     WHERE m.id = NEW.material_id;

    IF v_stock IS NULL THEN
        RAISE EXCEPTION 'Материал с идентификатором % не найден', NEW.material_id
            USING ERRCODE = 'check_violation';
    END IF;

    -- При обновлении строки списания возвращаем на склад прежнее количество.
    IF TG_OP = 'UPDATE' AND NEW.material_id = OLD.material_id THEN
        v_reserve := v_stock + OLD.quantity;
    ELSE
        v_reserve := v_stock;
    END IF;

    IF NEW.quantity > v_reserve THEN
        RAISE EXCEPTION
            'Недостаточно материала на складе: требуется %, доступно %',
            NEW.quantity, v_reserve
            USING ERRCODE = 'check_violation';
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_wom_stock_check ON work_order_materials;
CREATE TRIGGER trg_wom_stock_check
    BEFORE INSERT OR UPDATE ON work_order_materials
    FOR EACH ROW EXECUTE FUNCTION trg_wom_stock_check();

-- -----------------------------------------------------------------------------
-- 4.5 Движение остатка: списание уменьшает остаток, удаление строки
--     списания возвращает материал на склад.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION trg_wom_stock_apply()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        UPDATE materials
           SET stock_quantity = stock_quantity - NEW.quantity
         WHERE id = NEW.material_id;

    ELSIF TG_OP = 'UPDATE' THEN
        IF NEW.material_id = OLD.material_id THEN
            UPDATE materials
               SET stock_quantity = stock_quantity - (NEW.quantity - OLD.quantity)
             WHERE id = NEW.material_id;
        ELSE
            UPDATE materials
               SET stock_quantity = stock_quantity + OLD.quantity
             WHERE id = OLD.material_id;

            UPDATE materials
               SET stock_quantity = stock_quantity - NEW.quantity
             WHERE id = NEW.material_id;
        END IF;

    ELSIF TG_OP = 'DELETE' THEN
        UPDATE materials
           SET stock_quantity = stock_quantity + OLD.quantity
         WHERE id = OLD.material_id;
    END IF;

    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS trg_wom_stock_apply ON work_order_materials;
CREATE TRIGGER trg_wom_stock_apply
    AFTER INSERT OR UPDATE OR DELETE ON work_order_materials
    FOR EACH ROW EXECUTE FUNCTION trg_wom_stock_apply();

-- -----------------------------------------------------------------------------
-- 4.6 Занятость бригады: нельзя назначить бригаду на период, который
--     пересекается с другой её активной заявкой.
--     Активными считаются заявки в статусах «назначена» и «в работе».
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION trg_work_order_crew_overlap()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_number varchar(30);
BEGIN
    IF NEW.crew_id IS NOT NULL AND NEW.status IN ('назначена', 'в работе') THEN
        SELECT wo.number INTO v_number
          FROM work_orders wo
         WHERE wo.crew_id = NEW.crew_id
           AND wo.id <> NEW.id
           AND wo.status IN ('назначена', 'в работе')
           AND wo.planned_start_date <= NEW.planned_end_date
           AND wo.planned_end_date   >= NEW.planned_start_date
         LIMIT 1;

        IF v_number IS NOT NULL THEN
            RAISE EXCEPTION
                'Бригада уже занята в этом периоде: пересечение с заявкой %',
                v_number
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_work_order_crew_overlap ON work_orders;
CREATE TRIGGER trg_work_order_crew_overlap
    BEFORE INSERT OR UPDATE ON work_orders
    FOR EACH ROW EXECUTE FUNCTION trg_work_order_crew_overlap();
