-- =============================================================================
--  ТОиР-Проф 2027 · База данных · Файл 1/6 — схема (DDL)
--  СУБД: PostgreSQL 13+ (проект проверялся на 17)
--  Порядок применения: 01 → 02 → 03 → 04 → 05 → 06
--
--  Соглашения по именованию (критерий А.4 «единый стиль»):
--    · таблицы и поля — английский snake_case, таблицы во множественном числе;
--    · значения статусов — русские строки в нижнем регистре, потому что их
--      проверяют критерии дословно: UPDATE equipment SET status = 'в работе';
--    · даты — date, служебные отметки — timestamptz.
-- =============================================================================

BEGIN;

-- Повторное применение на чистой базе: снимаем объекты в обратном порядке.
DROP VIEW IF EXISTS v_work_orders_full CASCADE;

DROP TABLE IF EXISTS audit_log CASCADE;
DROP TABLE IF EXISTS work_order_status_history CASCADE;
DROP TABLE IF EXISTS equipment_status_history CASCADE;
DROP TABLE IF EXISTS work_order_materials CASCADE;
DROP TABLE IF EXISTS maintenance_schedule CASCADE;
DROP TABLE IF EXISTS work_orders CASCADE;
DROP TABLE IF EXISTS materials CASCADE;
DROP TABLE IF EXISTS maintenance_types CASCADE;
DROP TABLE IF EXISTS equipment CASCADE;
DROP TABLE IF EXISTS crew_members CASCADE;
DROP TABLE IF EXISTS crews CASCADE;
DROP TABLE IF EXISTS users CASCADE;
DROP TABLE IF EXISTS workshops CASCADE;
DROP TABLE IF EXISTS roles CASCADE;

-- =============================================================================
-- 1. Роли пользователей
-- =============================================================================
CREATE TABLE roles (
    id          smallserial  PRIMARY KEY,
    code        varchar(30)  NOT NULL,
    name        varchar(100) NOT NULL,
    description text,

    CONSTRAINT uq_roles_code UNIQUE (code)
);

-- =============================================================================
-- 2. Цеха
-- =============================================================================
CREATE TABLE workshops (
    id          bigserial   PRIMARY KEY,
    code        varchar(20) NOT NULL,
    name        varchar(150) NOT NULL,
    location    varchar(150),
    created_at  timestamptz NOT NULL DEFAULT now(),

    CONSTRAINT uq_workshops_code UNIQUE (code)
);

-- =============================================================================
-- 3. Пользователи
-- =============================================================================
CREATE TABLE users (
    id            bigserial    PRIMARY KEY,
    email         varchar(150) NOT NULL,
    password_hash varchar(255) NOT NULL,
    full_name     varchar(150) NOT NULL,
    phone         varchar(30),
    role_id       smallint     NOT NULL REFERENCES roles (id)     ON DELETE RESTRICT,
    workshop_id   bigint                REFERENCES workshops (id) ON DELETE SET NULL,
    position      varchar(100),
    birth_date    date,
    is_active     boolean      NOT NULL DEFAULT true,
    created_at    timestamptz  NOT NULL DEFAULT now(),
    updated_at    timestamptz  NOT NULL DEFAULT now(),

    CONSTRAINT uq_users_email UNIQUE (email),
    CONSTRAINT uq_users_phone UNIQUE (phone),
    CONSTRAINT ck_users_email_format CHECK (position('@' in email) > 1)
);

-- =============================================================================
-- 4. Ремонтные бригады
-- =============================================================================
CREATE TABLE crews (
    id             bigserial    PRIMARY KEY,
    code           varchar(20)  NOT NULL,
    name           varchar(100) NOT NULL,
    workshop_id    bigint       NOT NULL REFERENCES workshops (id) ON DELETE RESTRICT,
    leader_user_id bigint                REFERENCES users (id)     ON DELETE SET NULL,
    created_at     timestamptz  NOT NULL DEFAULT now(),

    CONSTRAINT uq_crews_code UNIQUE (code)
);

-- =============================================================================
-- 5. Состав бригад
-- =============================================================================
CREATE TABLE crew_members (
    id          bigserial PRIMARY KEY,
    crew_id     bigint    NOT NULL REFERENCES crews (id) ON DELETE CASCADE,
    user_id     bigint    NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    joined_date date      NOT NULL DEFAULT CURRENT_DATE,

    CONSTRAINT uq_crew_members_pair UNIQUE (crew_id, user_id)
);

-- =============================================================================
-- 6. Оборудование
-- =============================================================================
CREATE TABLE equipment (
    id                  bigserial    PRIMARY KEY,
    inventory_number    varchar(30)  NOT NULL,
    name                varchar(150) NOT NULL,
    model               varchar(100),
    manufacturer        varchar(100),
    workshop_id         bigint       NOT NULL REFERENCES workshops (id) ON DELETE RESTRICT,
    location            varchar(150),
    status              varchar(30)  NOT NULL DEFAULT 'в работе',
    commissioned_date   date         NOT NULL,
    decommissioned_date date,
    notes               text,
    created_at          timestamptz  NOT NULL DEFAULT now(),
    updated_at          timestamptz  NOT NULL DEFAULT now(),

    -- Критерий Б.1: уникальность инвентарного номера.
    CONSTRAINT uq_equipment_inventory_number UNIQUE (inventory_number),

    CONSTRAINT ck_equipment_status
        CHECK (status IN ('в работе', 'в ремонте', 'в простое', 'выведено из эксплуатации')),

    -- Критерий Б.1: дата списания строго позже даты ввода в эксплуатацию.
    CONSTRAINT ck_equipment_decommission_date
        CHECK (decommissioned_date IS NULL OR decommissioned_date > commissioned_date)
);

-- =============================================================================
-- 7. Виды технического обслуживания (справочник периодичности)
-- =============================================================================
CREATE TABLE maintenance_types (
    id            bigserial    PRIMARY KEY,
    code          varchar(20)  NOT NULL,
    name          varchar(150) NOT NULL,
    interval_days integer      NOT NULL,
    description   text,

    CONSTRAINT uq_maintenance_types_code UNIQUE (code),
    CONSTRAINT ck_maintenance_types_interval CHECK (interval_days > 0)
);

-- =============================================================================
-- 8. Материалы и запчасти
-- =============================================================================
CREATE TABLE materials (
    id             bigserial     PRIMARY KEY,
    sku            varchar(30)   NOT NULL,
    name           varchar(150)  NOT NULL,
    unit           varchar(20)   NOT NULL DEFAULT 'шт.',
    unit_price     numeric(12,2) NOT NULL DEFAULT 0,
    stock_quantity numeric(12,3) NOT NULL DEFAULT 0,
    min_quantity   numeric(12,3) NOT NULL DEFAULT 0,
    created_at     timestamptz   NOT NULL DEFAULT now(),
    updated_at     timestamptz   NOT NULL DEFAULT now(),

    CONSTRAINT uq_materials_sku        UNIQUE (sku),
    CONSTRAINT ck_materials_unit_price CHECK (unit_price >= 0),
    CONSTRAINT ck_materials_stock      CHECK (stock_quantity >= 0),
    CONSTRAINT ck_materials_min        CHECK (min_quantity >= 0)
);

-- =============================================================================
-- 9. Заявки на ремонт
-- =============================================================================
CREATE TABLE work_orders (
    id                  bigserial    PRIMARY KEY,
    number              varchar(30)  NOT NULL,
    equipment_id        bigint       NOT NULL REFERENCES equipment (id) ON DELETE RESTRICT,
    created_by_user_id  bigint       NOT NULL REFERENCES users (id)     ON DELETE RESTRICT,
    crew_id             bigint                REFERENCES crews (id)     ON DELETE SET NULL,
    status              varchar(30)  NOT NULL DEFAULT 'создана',
    priority            varchar(20)  NOT NULL DEFAULT 'средний',
    title               varchar(200) NOT NULL,
    description         text,
    created_date        date         NOT NULL DEFAULT CURRENT_DATE,
    planned_start_date  date         NOT NULL,
    planned_end_date    date         NOT NULL,
    actual_start_date   date,
    actual_end_date     date,
    completion_report   text,
    created_at          timestamptz  NOT NULL DEFAULT now(),
    updated_at          timestamptz  NOT NULL DEFAULT now(),

    CONSTRAINT uq_work_orders_number UNIQUE (number),

    CONSTRAINT ck_work_orders_status
        CHECK (status IN ('создана', 'назначена', 'в работе', 'выполнена', 'отменена')),

    CONSTRAINT ck_work_orders_priority
        CHECK (priority IN ('низкий', 'средний', 'высокий', 'аварийный')),

    -- Критерий Б.1: дата создания ≤ плановое начало < плановое окончание.
    CONSTRAINT ck_work_orders_planned_dates
        CHECK (planned_start_date >= created_date AND planned_end_date > planned_start_date),

    -- Выполненная заявка обязана иметь фактическую дату окончания.
    CONSTRAINT ck_work_orders_completed
        CHECK (status <> 'выполнена' OR actual_end_date IS NOT NULL)
);

-- =============================================================================
-- 10. График планового ТО
-- =============================================================================
CREATE TABLE maintenance_schedule (
    id                  bigserial   PRIMARY KEY,
    equipment_id        bigint      NOT NULL REFERENCES equipment (id)         ON DELETE CASCADE,
    maintenance_type_id bigint      NOT NULL REFERENCES maintenance_types (id) ON DELETE RESTRICT,
    planned_date        date        NOT NULL,
    status              varchar(30) NOT NULL DEFAULT 'запланировано',
    crew_id             bigint               REFERENCES crews (id)              ON DELETE SET NULL,
    completed_date      date,
    work_order_id       bigint               REFERENCES work_orders (id)        ON DELETE SET NULL,
    notes               text,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now(),

    -- Полный набор статусов из задания (6 значений).
    CONSTRAINT ck_schedule_status
        CHECK (status IN ('запланировано', 'назначено', 'выполняется',
                          'выполнено', 'отменено', 'просрочено')),

    -- «Выполнено» без даты выполнения — сломанная запись.
    CONSTRAINT ck_schedule_completed
        CHECK (status <> 'выполнено' OR completed_date IS NOT NULL),

    -- Одна единица оборудования, один вид ТО, одна дата — одна запись.
    CONSTRAINT uq_schedule_equipment_type_date
        UNIQUE (equipment_id, maintenance_type_id, planned_date)
);

-- =============================================================================
-- 11. Списание материалов по заявке
--     Критерий Б.1: ON DELETE CASCADE — строки списаний удаляются вместе
--     с заявкой, осиротевших записей не остаётся.
-- =============================================================================
CREATE TABLE work_order_materials (
    id            bigserial     PRIMARY KEY,
    work_order_id bigint        NOT NULL REFERENCES work_orders (id) ON DELETE CASCADE,
    material_id   bigint        NOT NULL REFERENCES materials (id)   ON DELETE RESTRICT,
    quantity      numeric(12,3) NOT NULL,
    unit_price    numeric(12,2) NOT NULL,
    created_at    timestamptz   NOT NULL DEFAULT now(),

    CONSTRAINT uq_wom_order_material UNIQUE (work_order_id, material_id),
    CONSTRAINT ck_wom_quantity       CHECK (quantity > 0),
    CONSTRAINT ck_wom_unit_price     CHECK (unit_price >= 0)
);

-- =============================================================================
-- 12. История статусов оборудования
-- =============================================================================
CREATE TABLE equipment_status_history (
    id                  bigserial   PRIMARY KEY,
    equipment_id        bigint      NOT NULL REFERENCES equipment (id) ON DELETE CASCADE,
    old_status          varchar(30),
    new_status          varchar(30) NOT NULL,
    changed_by_user_id  bigint               REFERENCES users (id)     ON DELETE SET NULL,
    changed_at          timestamptz NOT NULL DEFAULT now(),
    reason              text
);

-- =============================================================================
-- 13. История статусов заявок
-- =============================================================================
CREATE TABLE work_order_status_history (
    id                  bigserial   PRIMARY KEY,
    work_order_id       bigint      NOT NULL REFERENCES work_orders (id) ON DELETE CASCADE,
    old_status          varchar(30),
    new_status          varchar(30) NOT NULL,
    changed_by_user_id  bigint               REFERENCES users (id)       ON DELETE SET NULL,
    changed_at          timestamptz NOT NULL DEFAULT now(),
    comment             text
);

-- =============================================================================
-- 14. Журнал изменений (аудит)
-- =============================================================================
CREATE TABLE audit_log (
    id                 bigserial   PRIMARY KEY,
    table_name         varchar(60) NOT NULL,
    operation          varchar(10) NOT NULL,
    row_id             bigint,
    old_data           jsonb,
    new_data           jsonb,
    changed_by_user_id bigint               REFERENCES users (id) ON DELETE SET NULL,
    changed_at         timestamptz NOT NULL DEFAULT now(),

    CONSTRAINT ck_audit_log_operation
        CHECK (operation IN ('INSERT', 'UPDATE', 'DELETE'))
);

-- =============================================================================
-- Индексы по внешним ключам и полям отбора
-- =============================================================================
CREATE INDEX idx_users_role              ON users (role_id);
CREATE INDEX idx_users_workshop          ON users (workshop_id);
CREATE INDEX idx_crews_workshop          ON crews (workshop_id);
CREATE INDEX idx_crew_members_user       ON crew_members (user_id);
CREATE INDEX idx_equipment_workshop      ON equipment (workshop_id);
CREATE INDEX idx_equipment_status        ON equipment (status);
CREATE INDEX idx_work_orders_equipment   ON work_orders (equipment_id);
CREATE INDEX idx_work_orders_crew        ON work_orders (crew_id);
CREATE INDEX idx_work_orders_status      ON work_orders (status);
CREATE INDEX idx_work_orders_planned_end ON work_orders (planned_end_date);
CREATE INDEX idx_schedule_equipment      ON maintenance_schedule (equipment_id);
CREATE INDEX idx_schedule_planned_date   ON maintenance_schedule (planned_date);
CREATE INDEX idx_wom_material            ON work_order_materials (material_id);
CREATE INDEX idx_equipment_history_eq    ON equipment_status_history (equipment_id);
CREATE INDEX idx_work_order_history_wo   ON work_order_status_history (work_order_id);
CREATE INDEX idx_audit_log_changed_at    ON audit_log (changed_at);
CREATE INDEX idx_audit_log_table_row     ON audit_log (table_name, row_id);

COMMIT;
