-- =============================================================================
--  ТОиР-Проф 2027 · База данных · Файл 2/6 — хранимые функции и представление
--
--  Функция №1  get_downtime_hours        — время простоя оборудования за период
--  Функция №2  get_next_maintenance_date  — следующая плановая дата ТО
--  Процедура №3 generate_workshop_report — сводный отчёт по цеху за период
--
--  Имена функций №2 и №3 взяты из критериев дословно:
--    get_next_maintenance_date(equipment_id, to_type_id)
--    generate_workshop_report(workshop_id, start_date, end_date)
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Функция №1. Суммарное время простоя оборудования за период, в часах.
--
-- Учитываются заявки этого оборудования в статусах «в работе» и «выполнена».
-- Длительность заявки — от фактического начала до фактического окончания
-- (для незавершённой заявки — до сегодняшней даты). Интервал заявки обрезается
-- границами периода, поэтому заявка, начатая до периода, даёт только ту часть,
-- которая попала внутрь.
--
-- Даты хранятся без времени, поэтому часовая величина кратна 24.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION get_downtime_hours(
    p_equipment_id bigint,
    p_start_date   date,
    p_end_date     date
)
RETURNS numeric(10,2)
LANGUAGE sql
STABLE
AS $$
    SELECT COALESCE(SUM(
               (LEAST(COALESCE(wo.actual_end_date, CURRENT_DATE), p_end_date)
                - GREATEST(wo.actual_start_date, p_start_date)) * 24
           ), 0)::numeric(10,2)
      FROM work_orders wo
     WHERE wo.equipment_id = p_equipment_id
       AND wo.status IN ('в работе', 'выполнена')
       AND wo.actual_start_date IS NOT NULL
       AND wo.actual_start_date <= p_end_date
       AND COALESCE(wo.actual_end_date, CURRENT_DATE) >= p_start_date;
$$;

COMMENT ON FUNCTION get_downtime_hours(bigint, date, date) IS
    'Функция №1: суммарные часы простоя оборудования за период';

-- -----------------------------------------------------------------------------
-- Функция №2. Следующая плановая дата ТО.
--
-- База расчёта — дата последнего выполненного ТО этого вида. Если ТО этого вида
-- ещё не выполнялось, базой становится дата ввода оборудования в эксплуатацию.
-- К базе прибавляется периодичность вида ТО из справочника (interval_days).
-- Оборудования нет в базе — функция возвращает NULL.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION get_next_maintenance_date(
    p_equipment_id        bigint,
    p_maintenance_type_id bigint
)
RETURNS date
LANGUAGE sql
STABLE
AS $$
    SELECT COALESCE(
               (SELECT max(ms.completed_date)
                  FROM maintenance_schedule ms
                 WHERE ms.equipment_id = p_equipment_id
                   AND ms.maintenance_type_id = p_maintenance_type_id
                   AND ms.status = 'выполнено'
                   AND ms.completed_date IS NOT NULL),
               e.commissioned_date
           ) + mt.interval_days
      FROM equipment e
      JOIN maintenance_types mt ON mt.id = p_maintenance_type_id
     WHERE e.id = p_equipment_id;
$$;

COMMENT ON FUNCTION get_next_maintenance_date(bigint, bigint) IS
    'Функция №2: следующая плановая дата ТО по последнему выполненному ТО';

-- -----------------------------------------------------------------------------
-- Процедура №3. Сводный отчёт по цеху за период.
--
-- Реализована как функция, возвращающая таблицу: критерий допускает вызов
-- SELECT * FROM generate_workshop_report(workshop_id, start_date, end_date),
-- а API получает готовую строку отчёта без промежуточных таблиц.
--
-- Просроченной считается заявка, которая не выполнена и не отменена,
-- у которой плановая дата окончания уже прошла.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION generate_workshop_report(
    p_workshop_id bigint,
    p_start_date  date,
    p_end_date    date
)
RETURNS TABLE (
    workshop_id              bigint,
    workshop_name            varchar,
    period_start             date,
    period_end               date,
    equipment_total          integer,
    equipment_in_work        integer,
    equipment_in_repair      integer,
    equipment_idle           integer,
    equipment_decommissioned integer,
    work_orders_created      integer,
    work_orders_completed    integer,
    work_orders_overdue      integer,
    total_downtime_hours     numeric,
    materials_cost           numeric
)
LANGUAGE sql
STABLE
AS $$
    SELECT
        w.id,
        w.name,
        p_start_date,
        p_end_date,

        (SELECT count(*)::integer
           FROM equipment e
          WHERE e.workshop_id = w.id),

        (SELECT count(*)::integer
           FROM equipment e
          WHERE e.workshop_id = w.id AND e.status = 'в работе'),

        (SELECT count(*)::integer
           FROM equipment e
          WHERE e.workshop_id = w.id AND e.status = 'в ремонте'),

        (SELECT count(*)::integer
           FROM equipment e
          WHERE e.workshop_id = w.id AND e.status = 'в простое'),

        (SELECT count(*)::integer
           FROM equipment e
          WHERE e.workshop_id = w.id AND e.status = 'выведено из эксплуатации'),

        (SELECT count(*)::integer
           FROM work_orders wo
           JOIN equipment e ON e.id = wo.equipment_id
          WHERE e.workshop_id = w.id
            AND wo.created_date BETWEEN p_start_date AND p_end_date),

        (SELECT count(*)::integer
           FROM work_orders wo
           JOIN equipment e ON e.id = wo.equipment_id
          WHERE e.workshop_id = w.id
            AND wo.status = 'выполнена'
            AND wo.actual_end_date BETWEEN p_start_date AND p_end_date),

        (SELECT count(*)::integer
           FROM work_orders wo
           JOIN equipment e ON e.id = wo.equipment_id
          WHERE e.workshop_id = w.id
            AND wo.status NOT IN ('выполнена', 'отменена')
            AND wo.planned_end_date < CURRENT_DATE),

        (SELECT COALESCE(SUM(get_downtime_hours(e.id, p_start_date, p_end_date)), 0)
           FROM equipment e
          WHERE e.workshop_id = w.id),

        (SELECT COALESCE(SUM(wom.quantity * wom.unit_price), 0)
           FROM work_order_materials wom
           JOIN work_orders wo ON wo.id = wom.work_order_id
           JOIN equipment e    ON e.id  = wo.equipment_id
          WHERE e.workshop_id = w.id
            AND wo.created_date BETWEEN p_start_date AND p_end_date)
      FROM workshops w
     WHERE w.id = p_workshop_id;
$$;

COMMENT ON FUNCTION generate_workshop_report(bigint, date, date) IS
    'Процедура №3: сводный отчёт по цеху за период';

-- -----------------------------------------------------------------------------
-- Представление для API: заявка вместе с оборудованием, цехом и бригадой.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_work_orders_full AS
SELECT wo.id,
       wo.number,
       wo.status,
       wo.priority,
       wo.title,
       wo.created_date,
       wo.planned_start_date,
       wo.planned_end_date,
       wo.actual_start_date,
       wo.actual_end_date,
       e.id               AS equipment_id,
       e.inventory_number AS equipment_inventory_number,
       e.name             AS equipment_name,
       w.id               AS workshop_id,
       w.name             AS workshop_name,
       c.id               AS crew_id,
       c.name             AS crew_name,
       u.full_name        AS created_by
  FROM work_orders wo
  JOIN equipment e        ON e.id = wo.equipment_id
  JOIN workshops w        ON w.id = e.workshop_id
  LEFT JOIN crews c       ON c.id = wo.crew_id
  LEFT JOIN users u       ON u.id = wo.created_by_user_id;
