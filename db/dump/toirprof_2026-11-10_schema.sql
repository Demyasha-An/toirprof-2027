--
-- PostgreSQL database dump
--

\restrict Y4THOldOEsLb7nNVaI8nHQsDp9ulUqqn5amGca0zjdsr4YoS5DQGNwecOuuAV8g

-- Dumped from database version 17.11 (Debian 17.11-1.pgdg13+2)
-- Dumped by pg_dump version 17.11 (Debian 17.11-1.pgdg13+2)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: calculate_downtime(bigint, date, date); Type: FUNCTION; Schema: public; Owner: toirprof
--

CREATE FUNCTION public.calculate_downtime(equipment_id bigint, start_date date, end_date date) RETURNS numeric
    LANGUAGE plpgsql STABLE
    AS $$
#variable_conflict use_variable
DECLARE
    v_window_start timestamptz;
    v_window_end   timestamptz;
    v_exists       boolean;
    v_result       numeric;
BEGIN
    IF start_date IS NULL OR end_date IS NULL THEN
        RAISE EXCEPTION 'calculate_downtime: границы периода не могут быть NULL'
            USING ERRCODE = 'null_value_not_allowed';
    END IF;

    IF end_date < start_date THEN
        RAISE EXCEPTION 'calculate_downtime: окончание периода (%) раньше начала (%)',
            end_date, start_date
            USING ERRCODE = 'invalid_parameter_value';
    END IF;

    SELECT EXISTS (SELECT 1 FROM equipment e WHERE e.id = equipment_id)
      INTO v_exists;
    IF NOT v_exists THEN
        RAISE EXCEPTION 'calculate_downtime: оборудование id=% не найдено', equipment_id
            USING ERRCODE = 'no_data_found';
    END IF;

    v_window_start := start_date::timestamptz;
    v_window_end   := (end_date + 1)::timestamptz;

    SELECT COALESCE(ROUND(SUM(
               EXTRACT(EPOCH FROM (
                   LEAST(COALESCE(wo.actual_end, now()), v_window_end)
                   - GREATEST(wo.actual_start, v_window_start)
               )) / 3600.0
           ), 2), 0)
      INTO v_result
      FROM work_orders wo
     WHERE wo.equipment_id = equipment_id
       -- Простой — это уже начавшаяся работа, а не заявка в статусе «Создана».
       AND wo.status IN ('В работе', 'Ожидает материалов', 'Выполнена', 'Закрыта')
       AND wo.actual_start IS NOT NULL
       -- Пересечение интервала заявки с периодом отчёта.
       AND wo.actual_start < v_window_end
       AND COALESCE(wo.actual_end, now()) > v_window_start;

    RETURN v_result;
END;
$$;


ALTER FUNCTION public.calculate_downtime(equipment_id bigint, start_date date, end_date date) OWNER TO toirprof;

--
-- Name: FUNCTION calculate_downtime(equipment_id bigint, start_date date, end_date date); Type: COMMENT; Schema: public; Owner: toirprof
--

COMMENT ON FUNCTION public.calculate_downtime(equipment_id bigint, start_date date, end_date date) IS 'Суммарный простой оборудования в часах за период [start_date; end_date], по фактическим датам заявок в статусах «В работе», «Ожидает материалов», «Выполнена», «Закрыта». Простой обрезается границами периода.';


--
-- Name: generate_workshop_report(bigint, date, date); Type: FUNCTION; Schema: public; Owner: toirprof
--

CREATE FUNCTION public.generate_workshop_report(workshop_id bigint, start_date date, end_date date) RETURNS TABLE(section text, item text, value_num numeric, value_text text)
    LANGUAGE plpgsql STABLE
    AS $$
#variable_conflict use_variable
DECLARE
    v_workshop_name text;
    v_window_start  timestamptz;
    v_window_end    timestamptz;
BEGIN
    IF start_date IS NULL OR end_date IS NULL THEN
        RAISE EXCEPTION 'generate_workshop_report: границы периода не могут быть NULL'
            USING ERRCODE = 'null_value_not_allowed';
    END IF;

    IF end_date < start_date THEN
        RAISE EXCEPTION 'generate_workshop_report: окончание периода (%) раньше начала (%)',
            end_date, start_date
            USING ERRCODE = 'invalid_parameter_value';
    END IF;

    SELECT w.name INTO v_workshop_name FROM workshops w WHERE w.id = workshop_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'generate_workshop_report: цех id=% не найден', workshop_id
            USING ERRCODE = 'no_data_found';
    END IF;

    v_window_start := start_date::timestamptz;
    v_window_end   := (end_date + 1)::timestamptz;

    -- ---------------------------------------------------------------- шапка
    RETURN QUERY
    SELECT 'Цех'::text, 'Наименование'::text, NULL::numeric, v_workshop_name;

    RETURN QUERY
    SELECT 'Период'::text, 'Интервал'::text, NULL::numeric,
           to_char(start_date, 'DD.MM.YYYY') || ' — ' || to_char(end_date, 'DD.MM.YYYY');

    -- ------------------------------------------------- 1. Парк оборудования
    RETURN QUERY
    SELECT 'Парк оборудования'::text, 'Всего единиц'::text, count(*)::numeric, NULL::text
      FROM equipment e
     WHERE e.workshop_id = workshop_id;

    RETURN QUERY
    SELECT 'Статусы оборудования'::text, e.status::text, count(*)::numeric, NULL::text
      FROM equipment e
     WHERE e.workshop_id = workshop_id
     GROUP BY e.status
     ORDER BY count(*) DESC, e.status;

    -- ------------------------------------------------------------ 2. Заявки
    RETURN QUERY
    SELECT 'Заявки'::text, 'Создано за период'::text, count(*)::numeric, NULL::text
      FROM work_orders wo
      JOIN equipment e ON e.id = wo.equipment_id
     WHERE e.workshop_id = workshop_id
       AND wo.created_at >= v_window_start
       AND wo.created_at <  v_window_end;

    RETURN QUERY
    SELECT 'Заявки'::text, 'Выполнено за период'::text, count(*)::numeric, NULL::text
      FROM work_orders wo
      JOIN equipment e ON e.id = wo.equipment_id
     WHERE e.workshop_id = workshop_id
       AND wo.status IN ('Выполнена', 'Закрыта')
       AND wo.actual_end >= v_window_start
       AND wo.actual_end <  v_window_end;

    RETURN QUERY
    SELECT 'Заявки'::text, 'Просрочено'::text, count(*)::numeric, NULL::text
      FROM work_orders wo
      JOIN equipment e ON e.id = wo.equipment_id
     WHERE e.workshop_id = workshop_id
       AND wo.status NOT IN ('Выполнена', 'Закрыта', 'Отменена')
       AND wo.planned_end IS NOT NULL
       AND wo.planned_end < CURRENT_DATE;

    RETURN QUERY
    SELECT 'Заявки'::text, 'Открыто на конец периода'::text, count(*)::numeric, NULL::text
      FROM work_orders wo
      JOIN equipment e ON e.id = wo.equipment_id
     WHERE e.workshop_id = workshop_id
       AND wo.status NOT IN ('Выполнена', 'Закрыта', 'Отменена')
       AND wo.created_at < v_window_end;

    -- ---------------------------------------------- 3. Простой и длительность
    RETURN QUERY
    SELECT 'Простой'::text, 'Суммарно, ч'::text,
           COALESCE(SUM(calculate_downtime(e.id, start_date, end_date)), 0)::numeric,
           NULL::text
      FROM equipment e
     WHERE e.workshop_id = workshop_id;

    RETURN QUERY
    SELECT 'Простой'::text, 'Среднее время выполнения заявки, ч'::text,
           COALESCE(ROUND(AVG(
               EXTRACT(EPOCH FROM (wo.actual_end - wo.actual_start)) / 3600.0
           ), 2), 0)::numeric,
           NULL::text
      FROM work_orders wo
      JOIN equipment e ON e.id = wo.equipment_id
     WHERE e.workshop_id = workshop_id
       AND wo.actual_start IS NOT NULL
       AND wo.actual_end   IS NOT NULL
       AND wo.actual_end >= v_window_start
       AND wo.actual_end <  v_window_end;

    -- ------------------------------------------------ 4. Причины отказов
    RETURN QUERY
    SELECT 'Причины отказов'::text, wo.failure_reason::text, count(*)::numeric, NULL::text
      FROM work_orders wo
      JOIN equipment e ON e.id = wo.equipment_id
     WHERE e.workshop_id = workshop_id
       AND wo.order_type = 'Аварийная'
       AND wo.failure_reason IS NOT NULL
       AND wo.created_at >= v_window_start
       AND wo.created_at <  v_window_end
     GROUP BY wo.failure_reason
     ORDER BY count(*) DESC, wo.failure_reason
     LIMIT 5;

    -- ------------------------------------------------ 5. Топ-5 материалов
    RETURN QUERY
    SELECT 'Материалы'::text,
           m.sku || ' — ' || m.name,
           SUM(wom.quantity)::numeric,
           'расход: ' || to_char(SUM(wom.cost), 'FM999999990.00') || ' ₽'
      FROM work_order_materials wom
      JOIN materials m      ON m.id = wom.material_id
      JOIN work_orders wo   ON wo.id = wom.work_order_id
      JOIN equipment e      ON e.id = wo.equipment_id
     WHERE e.workshop_id = workshop_id
       AND wom.created_at >= v_window_start
       AND wom.created_at <  v_window_end
     GROUP BY m.sku, m.name
     ORDER BY SUM(wom.quantity) DESC, m.sku
     LIMIT 5;
END;
$$;


ALTER FUNCTION public.generate_workshop_report(workshop_id bigint, start_date date, end_date date) OWNER TO toirprof;

--
-- Name: FUNCTION generate_workshop_report(workshop_id bigint, start_date date, end_date date); Type: COMMENT; Schema: public; Owner: toirprof
--

COMMENT ON FUNCTION public.generate_workshop_report(workshop_id bigint, start_date date, end_date date) IS 'Сводный отчёт по цеху за период: парк оборудования и статусы, созданные/выполненные/просроченные заявки, суммарный простой, среднее время выполнения, частые причины отказов, топ-5 материалов по расходу. Возвращает таблицу.';


--
-- Name: get_next_maintenance_date(bigint, bigint); Type: FUNCTION; Schema: public; Owner: toirprof
--

CREATE FUNCTION public.get_next_maintenance_date(equipment_id bigint, to_type_id bigint) RETURNS date
    LANGUAGE plpgsql STABLE
    AS $$
#variable_conflict use_variable
DECLARE
    v_interval_days integer;
    v_commission    date;
    v_last_done     date;
BEGIN
    SELECT mt.interval_days
      INTO v_interval_days
      FROM maintenance_types mt
     WHERE mt.id = to_type_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'get_next_maintenance_date: вид ТО id=% не найден', to_type_id
            USING ERRCODE = 'no_data_found';
    END IF;

    SELECT e.commission_date
      INTO v_commission
      FROM equipment e
     WHERE e.id = equipment_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'get_next_maintenance_date: оборудование id=% не найдено', equipment_id
            USING ERRCODE = 'no_data_found';
    END IF;

    -- Последнее фактически выполненное ТО. completed_date заполняется при
    -- закрытии записи графика; если его нет, берём плановую дату.
    SELECT MAX(COALESCE(ms.completed_date, ms.planned_date))
      INTO v_last_done
      FROM maintenance_schedule ms
     WHERE ms.equipment_id = equipment_id
       AND ms.maintenance_type_id = to_type_id
       AND ms.status = 'Выполнено';

    IF v_interval_days IS NULL THEN
        RETURN NULL;
    END IF;

    -- Fallback: ТО ещё не выполнялось — считаем от ввода в эксплуатацию.
    RETURN COALESCE(v_last_done, v_commission) + v_interval_days;
END;
$$;


ALTER FUNCTION public.get_next_maintenance_date(equipment_id bigint, to_type_id bigint) OWNER TO toirprof;

--
-- Name: FUNCTION get_next_maintenance_date(equipment_id bigint, to_type_id bigint); Type: COMMENT; Schema: public; Owner: toirprof
--

COMMENT ON FUNCTION public.get_next_maintenance_date(equipment_id bigint, to_type_id bigint) IS 'Дата следующего ТО = последнее выполненное ТО этого вида + периодичность. Если ТО не выполнялось — дата ввода оборудования в эксплуатацию + периодичность.';


--
-- Name: trg_audit(); Type: FUNCTION; Schema: public; Owner: toirprof
--

CREATE FUNCTION public.trg_audit() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_user bigint;
    v_old  jsonb;
    v_new  jsonb;
    v_id   bigint;
BEGIN
    v_user := NULLIF(current_setting('app.user_id', true), '')::bigint;

    IF TG_OP = 'DELETE' THEN
        v_old := to_jsonb(OLD);
        v_new := NULL;
        v_id  := (v_old ->> 'id')::bigint;
    ELSIF TG_OP = 'INSERT' THEN
        v_old := NULL;
        v_new := to_jsonb(NEW);
        v_id  := (v_new ->> 'id')::bigint;
    ELSE
        v_old := to_jsonb(OLD);
        v_new := to_jsonb(NEW);
        v_id  := (v_new ->> 'id')::bigint;
    END IF;

    INSERT INTO operation_log (user_id, table_name, record_id, operation,
                               old_values, new_values)
    VALUES (
        (SELECT u.id FROM users u WHERE u.id = v_user),
        TG_TABLE_NAME,
        v_id,
        TG_OP,
        v_old,
        v_new
    );

    RETURN NULL;  -- AFTER-триггер, возвращаемое значение игнорируется
END;
$$;


ALTER FUNCTION public.trg_audit() OWNER TO toirprof;

--
-- Name: trg_equipment_status_guard(); Type: FUNCTION; Schema: public; Owner: toirprof
--

CREATE FUNCTION public.trg_equipment_status_guard() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    IF NEW.status IS DISTINCT FROM OLD.status
       AND OLD.status = 'Выведено из эксплуатации'
    THEN
        RAISE EXCEPTION
            'Оборудование % выведено из эксплуатации: смена статуса на «%» запрещена',
            OLD.inventory_number, NEW.status
            USING ERRCODE = 'check_violation',
                  HINT = 'Списанное оборудование не возвращается в работу. '
                         'Заведите новую единицу учёта.';
    END IF;

    RETURN NEW;
END;
$$;


ALTER FUNCTION public.trg_equipment_status_guard() OWNER TO toirprof;

--
-- Name: FUNCTION trg_equipment_status_guard(); Type: COMMENT; Schema: public; Owner: toirprof
--

COMMENT ON FUNCTION public.trg_equipment_status_guard() IS 'Запрещает менять статус оборудования, выведенного из эксплуатации. Изменение прочих полей списанной единицы разрешено.';


--
-- Name: trg_equipment_status_history(); Type: FUNCTION; Schema: public; Owner: toirprof
--

CREATE FUNCTION public.trg_equipment_status_history() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_user bigint;
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.status IS NOT DISTINCT FROM OLD.status THEN
        RETURN NEW;
    END IF;

    v_user := NULLIF(current_setting('app.user_id', true), '')::bigint;

    INSERT INTO equipment_status_history (equipment_id, status, changed_by, reason)
    VALUES (
        NEW.id,
        NEW.status,
        (SELECT u.id FROM users u WHERE u.id = v_user),
        CASE WHEN TG_OP = 'INSERT' THEN 'Первичная регистрация оборудования' END
    );

    RETURN NEW;
END;
$$;


ALTER FUNCTION public.trg_equipment_status_history() OWNER TO toirprof;

--
-- Name: trg_set_updated_at(); Type: FUNCTION; Schema: public; Owner: toirprof
--

CREATE FUNCTION public.trg_set_updated_at() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    NEW.updated_at := clock_timestamp();
    RETURN NEW;
END;
$$;


ALTER FUNCTION public.trg_set_updated_at() OWNER TO toirprof;

--
-- Name: trg_users_birth_date_check(); Type: FUNCTION; Schema: public; Owner: toirprof
--

CREATE FUNCTION public.trg_users_birth_date_check() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    IF NEW.birth_date IS NULL THEN
        RETURN NEW;
    END IF;

    IF NEW.birth_date >= CURRENT_DATE THEN
        RAISE EXCEPTION 'Пользователь %: дата рождения (%) должна быть в прошлом',
            NEW.email, NEW.birth_date
            USING ERRCODE = 'check_violation', COLUMN = 'birth_date';
    END IF;

    IF NEW.birth_date > CURRENT_DATE - INTERVAL '18 years' THEN
        RAISE EXCEPTION 'Пользователь %: возраст меньше 18 лет (дата рождения %)',
            NEW.email, NEW.birth_date
            USING ERRCODE = 'check_violation', COLUMN = 'birth_date';
    END IF;

    IF NEW.birth_date < CURRENT_DATE - INTERVAL '70 years' THEN
        RAISE EXCEPTION 'Пользователь %: возраст больше 70 лет (дата рождения %)',
            NEW.email, NEW.birth_date
            USING ERRCODE = 'check_violation', COLUMN = 'birth_date';
    END IF;

    IF NEW.registered_at IS NOT NULL AND NEW.birth_date >= NEW.registered_at::date THEN
        RAISE EXCEPTION 'Пользователь %: дата рождения (%) позже даты регистрации (%)',
            NEW.email, NEW.birth_date, NEW.registered_at::date
            USING ERRCODE = 'check_violation', COLUMN = 'birth_date';
    END IF;

    RETURN NEW;
END;
$$;


ALTER FUNCTION public.trg_users_birth_date_check() OWNER TO toirprof;

--
-- Name: trg_users_no_delete(); Type: FUNCTION; Schema: public; Owner: toirprof
--

CREATE FUNCTION public.trg_users_no_delete() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    RAISE EXCEPTION
        'Пользователь % нельзя удалить физически', OLD.email
        USING ERRCODE = 'check_violation',
              HINT = 'Установите is_active = false: учётная запись блокируется, '
                     'история заявок и журнал операций сохраняются.';
END;
$$;


ALTER FUNCTION public.trg_users_no_delete() OWNER TO toirprof;

--
-- Name: FUNCTION trg_users_no_delete(); Type: COMMENT; Schema: public; Owner: toirprof
--

COMMENT ON FUNCTION public.trg_users_no_delete() IS 'Запрещает DELETE пользователя: вместо удаления выполняется деактивация is_active = false.';


--
-- Name: trg_wom_stock_apply(); Type: FUNCTION; Schema: public; Owner: toirprof
--

CREATE FUNCTION public.trg_wom_stock_apply() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_delta numeric(14,2);
    v_stock numeric(14,2);
    v_min   numeric(14,2);
    v_sku   varchar(30);
BEGIN
    IF TG_OP = 'INSERT' THEN
        v_delta := -NEW.quantity;

    ELSIF TG_OP = 'DELETE' THEN
        v_delta := OLD.quantity;

    ELSE
        -- Материал заменили: вернуть прежний и списать новый.
        IF NEW.material_id <> OLD.material_id THEN
            UPDATE materials SET stock = stock + OLD.quantity
             WHERE id = OLD.material_id
            RETURNING stock, min_stock, sku INTO v_stock, v_min, v_sku;

            IF v_stock < v_min THEN
                RAISE WARNING 'Материал %: остаток % ниже минимального % — требуется заказ',
                    v_sku, v_stock, v_min;
            END IF;

            UPDATE materials SET stock = stock - NEW.quantity
             WHERE id = NEW.material_id
            RETURNING stock, min_stock, sku INTO v_stock, v_min, v_sku;

            IF v_stock < v_min THEN
                RAISE WARNING 'Материал %: остаток % ниже минимального % — требуется заказ',
                    v_sku, v_stock, v_min;
            END IF;

            RETURN NULL;
        END IF;

        v_delta := OLD.quantity - NEW.quantity;
        IF v_delta = 0 THEN
            RETURN NULL;
        END IF;
    END IF;

    UPDATE materials
       SET stock = stock + v_delta
     WHERE id = COALESCE(NEW.material_id, OLD.material_id)
    RETURNING stock, min_stock, sku INTO v_stock, v_min, v_sku;

    IF v_stock < v_min THEN
        RAISE WARNING 'Материал %: остаток % ниже минимального % — требуется заказ',
            v_sku, v_stock, v_min;
    END IF;

    RETURN NULL;
END;
$$;


ALTER FUNCTION public.trg_wom_stock_apply() OWNER TO toirprof;

--
-- Name: FUNCTION trg_wom_stock_apply(); Type: COMMENT; Schema: public; Owner: toirprof
--

COMMENT ON FUNCTION public.trg_wom_stock_apply() IS 'Списывает материал при добавлении в заявку, возвращает остаток при удалении или уменьшении количества и предупреждает о падении ниже min_stock.';


--
-- Name: trg_wom_stock_check(); Type: FUNCTION; Schema: public; Owner: toirprof
--

CREATE FUNCTION public.trg_wom_stock_check() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_stock     numeric(14,2);
    v_min_stock numeric(14,2);
    v_sku       varchar(30);
    v_available numeric(14,2);
BEGIN
    SELECT m.stock, m.min_stock, m.sku
      INTO v_stock, v_min_stock, v_sku
      FROM materials m
     WHERE m.id = NEW.material_id
       FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Материал id=% не найден', NEW.material_id
            USING ERRCODE = 'foreign_key_violation';
    END IF;

    v_available := v_stock;
    IF TG_OP = 'UPDATE' AND OLD.material_id = NEW.material_id THEN
        v_available := v_available + OLD.quantity;
    END IF;

    IF NEW.quantity > v_available THEN
        RAISE EXCEPTION
            'Материал %: недостаточно на складе (требуется %, доступно %)',
            v_sku, NEW.quantity, v_available
            USING ERRCODE = 'check_violation', COLUMN = 'quantity',
                  HINT = 'Уменьшите количество или оформите поступление материала.';
    END IF;

    RETURN NEW;
END;
$$;


ALTER FUNCTION public.trg_wom_stock_check() OWNER TO toirprof;

--
-- Name: FUNCTION trg_wom_stock_check(); Type: COMMENT; Schema: public; Owner: toirprof
--

COMMENT ON FUNCTION public.trg_wom_stock_check() IS 'Не даёт списать больше, чем есть на складе; читает остаток FOR UPDATE.';


--
-- Name: trg_work_order_crew_overlap(); Type: FUNCTION; Schema: public; Owner: toirprof
--

CREATE FUNCTION public.trg_work_order_crew_overlap() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_conflict record;
BEGIN
    IF NEW.crew_id IS NULL
       OR NEW.status IN ('Выполнена', 'Закрыта', 'Отменена')
       OR NEW.planned_start IS NULL
    THEN
        RETURN NEW;
    END IF;

    SELECT wo.number,
           wo.planned_start,
           wo.planned_end
      INTO v_conflict
      FROM work_orders wo
     WHERE wo.crew_id = NEW.crew_id
       AND wo.id IS DISTINCT FROM NEW.id
       AND wo.status NOT IN ('Выполнена', 'Закрыта', 'Отменена')
       AND wo.planned_start IS NOT NULL
       -- Пересечение двух замкнутых интервалов.
       AND wo.planned_start <= COALESCE(NEW.planned_end, NEW.planned_start)
       AND COALESCE(wo.planned_end, wo.planned_start) >= NEW.planned_start
     LIMIT 1;

    IF FOUND THEN
        RAISE EXCEPTION
            'Бригада уже занята заявкой % на период % — %',
            v_conflict.number, v_conflict.planned_start, v_conflict.planned_end
            USING ERRCODE = 'check_violation', COLUMN = 'crew_id',
                  HINT = 'Выберите другую бригаду или измените плановые даты.';
    END IF;

    RETURN NEW;
END;
$$;


ALTER FUNCTION public.trg_work_order_crew_overlap() OWNER TO toirprof;

--
-- Name: trg_work_order_dates_guard(); Type: FUNCTION; Schema: public; Owner: toirprof
--

CREATE FUNCTION public.trg_work_order_dates_guard() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    -- 1. Дата создания не может быть в будущем.
    IF NEW.created_at IS NOT NULL AND NEW.created_at::date > CURRENT_DATE THEN
        RAISE EXCEPTION
            'Заявка %: дата создания (%) не может быть в будущем',
            NEW.number, NEW.created_at::date
            USING ERRCODE = 'check_violation', COLUMN = 'created_at';
    END IF;

    -- 2. Плановое начало не раньше создания заявки.
    IF NEW.planned_start IS NOT NULL AND NEW.created_at IS NOT NULL
       AND NEW.planned_start < NEW.created_at::date
    THEN
        RAISE EXCEPTION
            'Заявка %: плановое начало (%) раньше даты создания (%)',
            NEW.number, NEW.planned_start, NEW.created_at::date
            USING ERRCODE = 'check_violation', COLUMN = 'planned_start';
    END IF;

    -- 3. Плановое окончание строго позже планового начала.
    IF NEW.planned_start IS NOT NULL AND NEW.planned_end IS NOT NULL
       AND NEW.planned_end <= NEW.planned_start
    THEN
        RAISE EXCEPTION
            'Заявка %: плановое окончание (%) должно быть позже начала (%)',
            NEW.number, NEW.planned_end, NEW.planned_start
            USING ERRCODE = 'check_violation', COLUMN = 'planned_end';
    END IF;

    -- 4. Фактическое начало не раньше создания заявки.
    IF NEW.actual_start IS NOT NULL AND NEW.created_at IS NOT NULL
       AND NEW.actual_start < NEW.created_at
    THEN
        RAISE EXCEPTION
            'Заявка %: фактическое начало (%) раньше даты создания (%)',
            NEW.number, NEW.actual_start, NEW.created_at
            USING ERRCODE = 'check_violation', COLUMN = 'actual_start';
    END IF;

    -- 5. Фактическое окончание строго позже фактического начала.
    IF NEW.actual_start IS NOT NULL AND NEW.actual_end IS NOT NULL
       AND NEW.actual_end <= NEW.actual_start
    THEN
        RAISE EXCEPTION
            'Заявка %: фактическое окончание (%) должно быть позже начала (%)',
            NEW.number, NEW.actual_end, NEW.actual_start
            USING ERRCODE = 'check_violation', COLUMN = 'actual_end';
    END IF;

    RETURN NEW;
END;
$$;


ALTER FUNCTION public.trg_work_order_dates_guard() OWNER TO toirprof;

--
-- Name: FUNCTION trg_work_order_dates_guard(); Type: COMMENT; Schema: public; Owner: toirprof
--

COMMENT ON FUNCTION public.trg_work_order_dates_guard() IS 'Проверяет хронологию дат заявки на INSERT и UPDATE: created_at <= today, planned_start >= created_at, planned_end > planned_start, actual_start >= created_at, actual_end > actual_start.';


--
-- Name: trg_work_order_number(); Type: FUNCTION; Schema: public; Owner: toirprof
--

CREATE FUNCTION public.trg_work_order_number() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_year  smallint;
    v_value integer;
BEGIN
    -- Номер, заданный явно, не переписываем: это нужно для импорта исторических
    -- заявок и для тестовых данных. Явно заданный, но некорректный номер тоже
    -- не переписываем — его отклонит CHECK формата. Иначе ограничение
    -- ck_work_orders_number_format нельзя было бы продемонстрировать: любая
    -- опечатка молча заменялась бы сгенерированным номером.
    IF NEW.number IS NOT NULL AND btrim(NEW.number) <> '' THEN
        RETURN NEW;
    END IF;

    v_year := EXTRACT(YEAR FROM COALESCE(NEW.created_at, now()))::smallint;

    INSERT INTO work_order_counters (year, last_value)
    VALUES (v_year, 0)
    ON CONFLICT (year) DO NOTHING;

    UPDATE work_order_counters
       SET last_value = last_value + 1
     WHERE year = v_year
    RETURNING last_value INTO v_value;

    NEW.number := 'Z-' || v_year::text || '-' || lpad(v_value::text, 4, '0');
    RETURN NEW;
END;
$$;


ALTER FUNCTION public.trg_work_order_number() OWNER TO toirprof;

--
-- Name: FUNCTION trg_work_order_number(); Type: COMMENT; Schema: public; Owner: toirprof
--

COMMENT ON FUNCTION public.trg_work_order_number() IS 'Присваивает номер Z-YYYY-XXXX из счётчика года под блокировкой строки.';


--
-- Name: trg_work_order_status_transition(); Type: FUNCTION; Schema: public; Owner: toirprof
--

CREATE FUNCTION public.trg_work_order_status_transition() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_allowed text[];
BEGIN
    IF NEW.status IS NOT DISTINCT FROM OLD.status THEN
        RETURN NEW;
    END IF;

    v_allowed := CASE OLD.status
        WHEN 'Создана'            THEN ARRAY['Назначена', 'Отменена']
        WHEN 'Назначена'          THEN ARRAY['В работе', 'Ожидает материалов', 'Отменена']
        WHEN 'В работе'           THEN ARRAY['Ожидает материалов', 'Выполнена']
        WHEN 'Ожидает материалов' THEN ARRAY['В работе', 'Выполнена']
        WHEN 'Выполнена'          THEN ARRAY['Закрыта']
        ELSE ARRAY[]::text[]
    END;

    IF NOT (NEW.status = ANY (v_allowed)) THEN
        RAISE EXCEPTION
            'Заявка %: переход «%» → «%» недопустим',
            OLD.number, OLD.status, NEW.status
            USING ERRCODE = 'check_violation', COLUMN = 'status',
                  HINT = CASE
                      WHEN OLD.status IN ('Закрыта', 'Отменена')
                          THEN 'Статус «' || OLD.status || '» терминальный: заявка не переоткрывается.'
                      ELSE 'Допустимые следующие статусы: ' || array_to_string(v_allowed, ', ') || '.'
                  END;
    END IF;

    -- Отмена возможна только до фактического начала работ.
    IF NEW.status = 'Отменена' AND OLD.actual_start IS NOT NULL THEN
        RAISE EXCEPTION
            'Заявка %: отмена запрещена — работы фактически начаты %',
            OLD.number, OLD.actual_start
            USING ERRCODE = 'check_violation', COLUMN = 'status',
                  HINT = 'Отмена после начала работ требует подтверждения с более высоким '
                         'уровнем авторизации; в рамках БД операция блокируется.';
    END IF;

    -- Закрытие требует фактического окончания и отчёта о выполненных работах.
    IF NEW.status = 'Закрыта' THEN
        IF NEW.actual_end IS NULL THEN
            RAISE EXCEPTION 'Заявка %: нельзя закрыть без фактического окончания работ',
                OLD.number
                USING ERRCODE = 'check_violation', COLUMN = 'actual_end';
        END IF;
        IF NEW.completion_report IS NULL OR btrim(NEW.completion_report) = '' THEN
            RAISE EXCEPTION 'Заявка %: нельзя закрыть без отчёта о выполненных работах',
                OLD.number
                USING ERRCODE = 'check_violation', COLUMN = 'completion_report';
        END IF;
    END IF;

    RETURN NEW;
END;
$$;


ALTER FUNCTION public.trg_work_order_status_transition() OWNER TO toirprof;

--
-- Name: FUNCTION trg_work_order_status_transition(); Type: COMMENT; Schema: public; Owner: toirprof
--

COMMENT ON FUNCTION public.trg_work_order_status_transition() IS 'Разрешает только последовательные переходы статусов заявки, запрещает отмену после фактического начала работ и закрытие без actual_end и completion_report.';


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: crew_members; Type: TABLE; Schema: public; Owner: toirprof
--

CREATE TABLE public.crew_members (
    id bigint NOT NULL,
    crew_id bigint NOT NULL,
    user_id bigint NOT NULL,
    joined_at date DEFAULT CURRENT_DATE NOT NULL
);


ALTER TABLE public.crew_members OWNER TO toirprof;

--
-- Name: crew_members_id_seq; Type: SEQUENCE; Schema: public; Owner: toirprof
--

CREATE SEQUENCE public.crew_members_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.crew_members_id_seq OWNER TO toirprof;

--
-- Name: crew_members_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: toirprof
--

ALTER SEQUENCE public.crew_members_id_seq OWNED BY public.crew_members.id;


--
-- Name: crews; Type: TABLE; Schema: public; Owner: toirprof
--

CREATE TABLE public.crews (
    id bigint NOT NULL,
    code character varying(20) NOT NULL,
    name character varying(100) NOT NULL,
    specialty character varying(80),
    workshop_id bigint,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.crews OWNER TO toirprof;

--
-- Name: crews_id_seq; Type: SEQUENCE; Schema: public; Owner: toirprof
--

CREATE SEQUENCE public.crews_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.crews_id_seq OWNER TO toirprof;

--
-- Name: crews_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: toirprof
--

ALTER SEQUENCE public.crews_id_seq OWNED BY public.crews.id;


--
-- Name: equipment; Type: TABLE; Schema: public; Owner: toirprof
--

CREATE TABLE public.equipment (
    id bigint NOT NULL,
    inventory_number character varying(30) NOT NULL,
    name character varying(150) NOT NULL,
    model character varying(100),
    serial_number character varying(60),
    manufacturer character varying(120),
    workshop_id bigint NOT NULL,
    commission_date date NOT NULL,
    start_date date NOT NULL,
    decommission_date date,
    status character varying(40) DEFAULT 'В работе'::character varying NOT NULL,
    criticality smallint DEFAULT 3 NOT NULL,
    warranty_until date,
    passport_url character varying(300),
    notes text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_by bigint,
    updated_by bigint,
    CONSTRAINT ck_equipment_criticality CHECK (((criticality >= 1) AND (criticality <= 5))),
    CONSTRAINT ck_equipment_dates_order CHECK (((commission_date <= start_date) AND (start_date <= CURRENT_DATE))),
    CONSTRAINT ck_equipment_decommission_date CHECK (((decommission_date IS NULL) OR (decommission_date > commission_date))),
    CONSTRAINT ck_equipment_decommission_status CHECK ((((status)::text = 'Выведено из эксплуатации'::text) = (decommission_date IS NOT NULL))),
    CONSTRAINT ck_equipment_status CHECK (((status)::text = ANY ((ARRAY['В работе'::character varying, 'В ремонте'::character varying, 'В простое'::character varying, 'Выведено из эксплуатации'::character varying])::text[])))
);


ALTER TABLE public.equipment OWNER TO toirprof;

--
-- Name: equipment_id_seq; Type: SEQUENCE; Schema: public; Owner: toirprof
--

CREATE SEQUENCE public.equipment_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.equipment_id_seq OWNER TO toirprof;

--
-- Name: equipment_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: toirprof
--

ALTER SEQUENCE public.equipment_id_seq OWNED BY public.equipment.id;


--
-- Name: equipment_status_history; Type: TABLE; Schema: public; Owner: toirprof
--

CREATE TABLE public.equipment_status_history (
    id bigint NOT NULL,
    equipment_id bigint NOT NULL,
    status character varying(40) NOT NULL,
    changed_at timestamp with time zone DEFAULT now() NOT NULL,
    changed_by bigint,
    reason text,
    CONSTRAINT ck_esh_status CHECK (((status)::text = ANY ((ARRAY['В работе'::character varying, 'В ремонте'::character varying, 'В простое'::character varying, 'Выведено из эксплуатации'::character varying])::text[])))
);


ALTER TABLE public.equipment_status_history OWNER TO toirprof;

--
-- Name: equipment_status_history_id_seq; Type: SEQUENCE; Schema: public; Owner: toirprof
--

CREATE SEQUENCE public.equipment_status_history_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.equipment_status_history_id_seq OWNER TO toirprof;

--
-- Name: equipment_status_history_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: toirprof
--

ALTER SEQUENCE public.equipment_status_history_id_seq OWNED BY public.equipment_status_history.id;


--
-- Name: maintenance_schedule; Type: TABLE; Schema: public; Owner: toirprof
--

CREATE TABLE public.maintenance_schedule (
    id bigint NOT NULL,
    equipment_id bigint NOT NULL,
    maintenance_type_id bigint NOT NULL,
    planned_date date NOT NULL,
    status character varying(30) DEFAULT 'Запланировано'::character varying NOT NULL,
    crew_id bigint,
    completed_date date,
    work_order_id bigint,
    notes text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_schedule_completed CHECK ((((status)::text <> 'Выполнено'::text) OR (completed_date IS NOT NULL))),
    CONSTRAINT ck_schedule_status CHECK (((status)::text = ANY ((ARRAY['Запланировано'::character varying, 'Назначено'::character varying, 'Выполняется'::character varying, 'Выполнено'::character varying, 'Отменено'::character varying, 'Просрочено'::character varying])::text[])))
);


ALTER TABLE public.maintenance_schedule OWNER TO toirprof;

--
-- Name: maintenance_schedule_id_seq; Type: SEQUENCE; Schema: public; Owner: toirprof
--

CREATE SEQUENCE public.maintenance_schedule_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.maintenance_schedule_id_seq OWNER TO toirprof;

--
-- Name: maintenance_schedule_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: toirprof
--

ALTER SEQUENCE public.maintenance_schedule_id_seq OWNED BY public.maintenance_schedule.id;


--
-- Name: maintenance_types; Type: TABLE; Schema: public; Owner: toirprof
--

CREATE TABLE public.maintenance_types (
    id bigint NOT NULL,
    code character varying(20) NOT NULL,
    name character varying(120) NOT NULL,
    description text,
    interval_days integer,
    interval_hours integer,
    planned_duration_hours numeric(6,2) DEFAULT 0 NOT NULL,
    requires_shutdown boolean DEFAULT true NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    CONSTRAINT ck_maintenance_types_duration CHECK ((planned_duration_hours >= (0)::numeric)),
    CONSTRAINT ck_maintenance_types_interval CHECK (((interval_days IS NULL) OR (interval_days > 0))),
    CONSTRAINT ck_maintenance_types_interval_hours CHECK (((interval_hours IS NULL) OR (interval_hours > 0)))
);


ALTER TABLE public.maintenance_types OWNER TO toirprof;

--
-- Name: maintenance_types_id_seq; Type: SEQUENCE; Schema: public; Owner: toirprof
--

CREATE SEQUENCE public.maintenance_types_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.maintenance_types_id_seq OWNER TO toirprof;

--
-- Name: maintenance_types_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: toirprof
--

ALTER SEQUENCE public.maintenance_types_id_seq OWNED BY public.maintenance_types.id;


--
-- Name: materials; Type: TABLE; Schema: public; Owner: toirprof
--

CREATE TABLE public.materials (
    id bigint NOT NULL,
    sku character varying(30) NOT NULL,
    name character varying(150) NOT NULL,
    unit character varying(20) NOT NULL,
    stock numeric(14,2) DEFAULT 0 NOT NULL,
    min_stock numeric(14,2) DEFAULT 0 NOT NULL,
    location character varying(120),
    price numeric(14,2) DEFAULT 0 NOT NULL,
    supplier character varying(150),
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_materials_min_stock CHECK ((min_stock >= (0)::numeric)),
    CONSTRAINT ck_materials_price CHECK ((price >= (0)::numeric)),
    CONSTRAINT ck_materials_stock CHECK ((stock >= (0)::numeric)),
    CONSTRAINT ck_materials_unit_not_blank CHECK ((btrim((unit)::text) <> ''::text))
);


ALTER TABLE public.materials OWNER TO toirprof;

--
-- Name: materials_id_seq; Type: SEQUENCE; Schema: public; Owner: toirprof
--

CREATE SEQUENCE public.materials_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.materials_id_seq OWNER TO toirprof;

--
-- Name: materials_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: toirprof
--

ALTER SEQUENCE public.materials_id_seq OWNED BY public.materials.id;


--
-- Name: operation_log; Type: TABLE; Schema: public; Owner: toirprof
--

CREATE TABLE public.operation_log (
    id bigint NOT NULL,
    user_id bigint,
    table_name character varying(60) NOT NULL,
    record_id bigint,
    operation character varying(10) NOT NULL,
    old_values jsonb,
    new_values jsonb,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_operation_log_operation CHECK (((operation)::text = ANY ((ARRAY['INSERT'::character varying, 'UPDATE'::character varying, 'DELETE'::character varying])::text[])))
);


ALTER TABLE public.operation_log OWNER TO toirprof;

--
-- Name: operation_log_id_seq; Type: SEQUENCE; Schema: public; Owner: toirprof
--

CREATE SEQUENCE public.operation_log_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.operation_log_id_seq OWNER TO toirprof;

--
-- Name: operation_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: toirprof
--

ALTER SEQUENCE public.operation_log_id_seq OWNED BY public.operation_log.id;


--
-- Name: roles; Type: TABLE; Schema: public; Owner: toirprof
--

CREATE TABLE public.roles (
    id bigint NOT NULL,
    code character varying(30) NOT NULL,
    name character varying(60) NOT NULL,
    description text,
    CONSTRAINT ck_roles_code_not_blank CHECK ((btrim((code)::text) <> ''::text))
);


ALTER TABLE public.roles OWNER TO toirprof;

--
-- Name: roles_id_seq; Type: SEQUENCE; Schema: public; Owner: toirprof
--

CREATE SEQUENCE public.roles_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.roles_id_seq OWNER TO toirprof;

--
-- Name: roles_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: toirprof
--

ALTER SEQUENCE public.roles_id_seq OWNED BY public.roles.id;


--
-- Name: users; Type: TABLE; Schema: public; Owner: toirprof
--

CREATE TABLE public.users (
    id bigint NOT NULL,
    email character varying(120) NOT NULL,
    phone character varying(20) NOT NULL,
    last_name character varying(60) NOT NULL,
    first_name character varying(60) NOT NULL,
    middle_name character varying(60),
    password_hash character varying(200) NOT NULL,
    role_id bigint NOT NULL,
    workshop_id bigint,
    birth_date date,
    is_active boolean DEFAULT true NOT NULL,
    registered_at timestamp with time zone DEFAULT now() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_users_birth_date CHECK (((birth_date IS NULL) OR ((birth_date >= '1940-01-01'::date) AND (birth_date < CURRENT_DATE)))),
    CONSTRAINT ck_users_email_format CHECK (((email)::text ~ '^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$'::text)),
    CONSTRAINT ck_users_phone_format CHECK (((phone)::text ~ '^\+?[0-9]{10,15}$'::text))
);


ALTER TABLE public.users OWNER TO toirprof;

--
-- Name: users_id_seq; Type: SEQUENCE; Schema: public; Owner: toirprof
--

CREATE SEQUENCE public.users_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.users_id_seq OWNER TO toirprof;

--
-- Name: users_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: toirprof
--

ALTER SEQUENCE public.users_id_seq OWNED BY public.users.id;


--
-- Name: work_order_counters; Type: TABLE; Schema: public; Owner: toirprof
--

CREATE TABLE public.work_order_counters (
    year smallint NOT NULL,
    last_value integer DEFAULT 0 NOT NULL,
    CONSTRAINT ck_wo_counters_value CHECK ((last_value >= 0))
);


ALTER TABLE public.work_order_counters OWNER TO toirprof;

--
-- Name: work_order_materials; Type: TABLE; Schema: public; Owner: toirprof
--

CREATE TABLE public.work_order_materials (
    id bigint NOT NULL,
    work_order_id bigint NOT NULL,
    material_id bigint NOT NULL,
    quantity numeric(14,2) NOT NULL,
    unit_price numeric(14,2) NOT NULL,
    cost numeric(14,2) GENERATED ALWAYS AS ((quantity * unit_price)) STORED,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_wom_quantity CHECK ((quantity > (0)::numeric)),
    CONSTRAINT ck_wom_unit_price CHECK ((unit_price >= (0)::numeric))
);


ALTER TABLE public.work_order_materials OWNER TO toirprof;

--
-- Name: work_order_materials_id_seq; Type: SEQUENCE; Schema: public; Owner: toirprof
--

CREATE SEQUENCE public.work_order_materials_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.work_order_materials_id_seq OWNER TO toirprof;

--
-- Name: work_order_materials_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: toirprof
--

ALTER SEQUENCE public.work_order_materials_id_seq OWNED BY public.work_order_materials.id;


--
-- Name: work_orders; Type: TABLE; Schema: public; Owner: toirprof
--

CREATE TABLE public.work_orders (
    id bigint NOT NULL,
    number character varying(20) NOT NULL,
    order_type character varying(20) DEFAULT 'Текущая'::character varying NOT NULL,
    equipment_id bigint NOT NULL,
    maintenance_type_id bigint,
    schedule_id bigint,
    crew_id bigint,
    created_by bigint NOT NULL,
    assigned_to bigint,
    priority character varying(20) DEFAULT 'Средний'::character varying NOT NULL,
    status character varying(30) DEFAULT 'Создана'::character varying NOT NULL,
    title character varying(200) NOT NULL,
    description text,
    failure_reason text,
    planned_start date,
    planned_end date,
    actual_start timestamp with time zone,
    actual_end timestamp with time zone,
    downtime_hours numeric(10,2),
    completion_report text,
    closed_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_work_orders_actual_dates CHECK (((actual_start IS NULL) OR (actual_end IS NULL) OR (actual_end > actual_start))),
    CONSTRAINT ck_work_orders_downtime CHECK (((downtime_hours IS NULL) OR (downtime_hours >= (0)::numeric))),
    CONSTRAINT ck_work_orders_emergency_reason CHECK ((((order_type)::text <> 'Аварийная'::text) OR ((failure_reason IS NOT NULL) AND (btrim(failure_reason) <> ''::text)))),
    CONSTRAINT ck_work_orders_number_format CHECK (((number)::text ~ '^Z-[0-9]{4}-[0-9]{4}$'::text)),
    CONSTRAINT ck_work_orders_planned_dates CHECK (((planned_start IS NULL) OR (planned_end IS NULL) OR (planned_end > planned_start))),
    CONSTRAINT ck_work_orders_priority CHECK (((priority)::text = ANY ((ARRAY['Низкий'::character varying, 'Средний'::character varying, 'Высокий'::character varying, 'Критический'::character varying])::text[]))),
    CONSTRAINT ck_work_orders_status CHECK (((status)::text = ANY ((ARRAY['Создана'::character varying, 'Назначена'::character varying, 'В работе'::character varying, 'Ожидает материалов'::character varying, 'Выполнена'::character varying, 'Закрыта'::character varying, 'Отменена'::character varying])::text[]))),
    CONSTRAINT ck_work_orders_type CHECK (((order_type)::text = ANY ((ARRAY['Плановая'::character varying, 'Аварийная'::character varying, 'Текущая'::character varying])::text[])))
);


ALTER TABLE public.work_orders OWNER TO toirprof;

--
-- Name: work_orders_id_seq; Type: SEQUENCE; Schema: public; Owner: toirprof
--

CREATE SEQUENCE public.work_orders_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.work_orders_id_seq OWNER TO toirprof;

--
-- Name: work_orders_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: toirprof
--

ALTER SEQUENCE public.work_orders_id_seq OWNED BY public.work_orders.id;


--
-- Name: workshops; Type: TABLE; Schema: public; Owner: toirprof
--

CREATE TABLE public.workshops (
    id bigint NOT NULL,
    code character varying(20) NOT NULL,
    name character varying(100) NOT NULL,
    CONSTRAINT ck_workshops_name_not_blank CHECK ((btrim((name)::text) <> ''::text))
);


ALTER TABLE public.workshops OWNER TO toirprof;

--
-- Name: workshops_id_seq; Type: SEQUENCE; Schema: public; Owner: toirprof
--

CREATE SEQUENCE public.workshops_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.workshops_id_seq OWNER TO toirprof;

--
-- Name: workshops_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: toirprof
--

ALTER SEQUENCE public.workshops_id_seq OWNED BY public.workshops.id;


--
-- Name: crew_members id; Type: DEFAULT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.crew_members ALTER COLUMN id SET DEFAULT nextval('public.crew_members_id_seq'::regclass);


--
-- Name: crews id; Type: DEFAULT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.crews ALTER COLUMN id SET DEFAULT nextval('public.crews_id_seq'::regclass);


--
-- Name: equipment id; Type: DEFAULT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.equipment ALTER COLUMN id SET DEFAULT nextval('public.equipment_id_seq'::regclass);


--
-- Name: equipment_status_history id; Type: DEFAULT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.equipment_status_history ALTER COLUMN id SET DEFAULT nextval('public.equipment_status_history_id_seq'::regclass);


--
-- Name: maintenance_schedule id; Type: DEFAULT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.maintenance_schedule ALTER COLUMN id SET DEFAULT nextval('public.maintenance_schedule_id_seq'::regclass);


--
-- Name: maintenance_types id; Type: DEFAULT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.maintenance_types ALTER COLUMN id SET DEFAULT nextval('public.maintenance_types_id_seq'::regclass);


--
-- Name: materials id; Type: DEFAULT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.materials ALTER COLUMN id SET DEFAULT nextval('public.materials_id_seq'::regclass);


--
-- Name: operation_log id; Type: DEFAULT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.operation_log ALTER COLUMN id SET DEFAULT nextval('public.operation_log_id_seq'::regclass);


--
-- Name: roles id; Type: DEFAULT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.roles ALTER COLUMN id SET DEFAULT nextval('public.roles_id_seq'::regclass);


--
-- Name: users id; Type: DEFAULT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.users ALTER COLUMN id SET DEFAULT nextval('public.users_id_seq'::regclass);


--
-- Name: work_order_materials id; Type: DEFAULT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.work_order_materials ALTER COLUMN id SET DEFAULT nextval('public.work_order_materials_id_seq'::regclass);


--
-- Name: work_orders id; Type: DEFAULT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.work_orders ALTER COLUMN id SET DEFAULT nextval('public.work_orders_id_seq'::regclass);


--
-- Name: workshops id; Type: DEFAULT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.workshops ALTER COLUMN id SET DEFAULT nextval('public.workshops_id_seq'::regclass);


--
-- Name: crew_members crew_members_pkey; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.crew_members
    ADD CONSTRAINT crew_members_pkey PRIMARY KEY (id);


--
-- Name: crews crews_pkey; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.crews
    ADD CONSTRAINT crews_pkey PRIMARY KEY (id);


--
-- Name: equipment equipment_pkey; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.equipment
    ADD CONSTRAINT equipment_pkey PRIMARY KEY (id);


--
-- Name: equipment_status_history equipment_status_history_pkey; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.equipment_status_history
    ADD CONSTRAINT equipment_status_history_pkey PRIMARY KEY (id);


--
-- Name: maintenance_schedule maintenance_schedule_pkey; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.maintenance_schedule
    ADD CONSTRAINT maintenance_schedule_pkey PRIMARY KEY (id);


--
-- Name: maintenance_types maintenance_types_pkey; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.maintenance_types
    ADD CONSTRAINT maintenance_types_pkey PRIMARY KEY (id);


--
-- Name: materials materials_pkey; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.materials
    ADD CONSTRAINT materials_pkey PRIMARY KEY (id);


--
-- Name: operation_log operation_log_pkey; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.operation_log
    ADD CONSTRAINT operation_log_pkey PRIMARY KEY (id);


--
-- Name: roles roles_pkey; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT roles_pkey PRIMARY KEY (id);


--
-- Name: crew_members uq_crew_members; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.crew_members
    ADD CONSTRAINT uq_crew_members UNIQUE (crew_id, user_id);


--
-- Name: crews uq_crews_code; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.crews
    ADD CONSTRAINT uq_crews_code UNIQUE (code);


--
-- Name: equipment uq_equipment_inventory_number; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.equipment
    ADD CONSTRAINT uq_equipment_inventory_number UNIQUE (inventory_number);


--
-- Name: maintenance_types uq_maintenance_types_code; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.maintenance_types
    ADD CONSTRAINT uq_maintenance_types_code UNIQUE (code);


--
-- Name: materials uq_materials_sku; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.materials
    ADD CONSTRAINT uq_materials_sku UNIQUE (sku);


--
-- Name: roles uq_roles_code; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT uq_roles_code UNIQUE (code);


--
-- Name: maintenance_schedule uq_schedule_slot; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.maintenance_schedule
    ADD CONSTRAINT uq_schedule_slot UNIQUE (equipment_id, maintenance_type_id, planned_date);


--
-- Name: users uq_users_email; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT uq_users_email UNIQUE (email);


--
-- Name: users uq_users_phone; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT uq_users_phone UNIQUE (phone);


--
-- Name: work_order_materials uq_wom_order_material; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.work_order_materials
    ADD CONSTRAINT uq_wom_order_material UNIQUE (work_order_id, material_id);


--
-- Name: work_orders uq_work_orders_number; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.work_orders
    ADD CONSTRAINT uq_work_orders_number UNIQUE (number);


--
-- Name: workshops uq_workshops_code; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.workshops
    ADD CONSTRAINT uq_workshops_code UNIQUE (code);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: work_order_counters work_order_counters_pkey; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.work_order_counters
    ADD CONSTRAINT work_order_counters_pkey PRIMARY KEY (year);


--
-- Name: work_order_materials work_order_materials_pkey; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.work_order_materials
    ADD CONSTRAINT work_order_materials_pkey PRIMARY KEY (id);


--
-- Name: work_orders work_orders_pkey; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.work_orders
    ADD CONSTRAINT work_orders_pkey PRIMARY KEY (id);


--
-- Name: workshops workshops_pkey; Type: CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.workshops
    ADD CONSTRAINT workshops_pkey PRIMARY KEY (id);


--
-- Name: ix_crew_members_user; Type: INDEX; Schema: public; Owner: toirprof
--

CREATE INDEX ix_crew_members_user ON public.crew_members USING btree (user_id);


--
-- Name: ix_equipment_status; Type: INDEX; Schema: public; Owner: toirprof
--

CREATE INDEX ix_equipment_status ON public.equipment USING btree (status);


--
-- Name: ix_equipment_workshop; Type: INDEX; Schema: public; Owner: toirprof
--

CREATE INDEX ix_equipment_workshop ON public.equipment USING btree (workshop_id);


--
-- Name: ix_esh_equipment; Type: INDEX; Schema: public; Owner: toirprof
--

CREATE INDEX ix_esh_equipment ON public.equipment_status_history USING btree (equipment_id, changed_at DESC);


--
-- Name: ix_log_created; Type: INDEX; Schema: public; Owner: toirprof
--

CREATE INDEX ix_log_created ON public.operation_log USING btree (created_at DESC);


--
-- Name: ix_log_record; Type: INDEX; Schema: public; Owner: toirprof
--

CREATE INDEX ix_log_record ON public.operation_log USING btree (table_name, record_id);


--
-- Name: ix_schedule_equipment; Type: INDEX; Schema: public; Owner: toirprof
--

CREATE INDEX ix_schedule_equipment ON public.maintenance_schedule USING btree (equipment_id);


--
-- Name: ix_schedule_planned; Type: INDEX; Schema: public; Owner: toirprof
--

CREATE INDEX ix_schedule_planned ON public.maintenance_schedule USING btree (planned_date);


--
-- Name: ix_schedule_status; Type: INDEX; Schema: public; Owner: toirprof
--

CREATE INDEX ix_schedule_status ON public.maintenance_schedule USING btree (status);


--
-- Name: ix_users_role; Type: INDEX; Schema: public; Owner: toirprof
--

CREATE INDEX ix_users_role ON public.users USING btree (role_id);


--
-- Name: ix_users_workshop; Type: INDEX; Schema: public; Owner: toirprof
--

CREATE INDEX ix_users_workshop ON public.users USING btree (workshop_id);


--
-- Name: ix_wo_created; Type: INDEX; Schema: public; Owner: toirprof
--

CREATE INDEX ix_wo_created ON public.work_orders USING btree (created_at);


--
-- Name: ix_wo_crew; Type: INDEX; Schema: public; Owner: toirprof
--

CREATE INDEX ix_wo_crew ON public.work_orders USING btree (crew_id);


--
-- Name: ix_wo_equipment; Type: INDEX; Schema: public; Owner: toirprof
--

CREATE INDEX ix_wo_equipment ON public.work_orders USING btree (equipment_id);


--
-- Name: ix_wo_priority; Type: INDEX; Schema: public; Owner: toirprof
--

CREATE INDEX ix_wo_priority ON public.work_orders USING btree (priority);


--
-- Name: ix_wo_status; Type: INDEX; Schema: public; Owner: toirprof
--

CREATE INDEX ix_wo_status ON public.work_orders USING btree (status);


--
-- Name: ix_wom_material; Type: INDEX; Schema: public; Owner: toirprof
--

CREATE INDEX ix_wom_material ON public.work_order_materials USING btree (material_id);


--
-- Name: ix_wom_work_order; Type: INDEX; Schema: public; Owner: toirprof
--

CREATE INDEX ix_wom_work_order ON public.work_order_materials USING btree (work_order_id);


--
-- Name: equipment trg_audit_equipment; Type: TRIGGER; Schema: public; Owner: toirprof
--

CREATE TRIGGER trg_audit_equipment AFTER INSERT OR DELETE OR UPDATE ON public.equipment FOR EACH ROW EXECUTE FUNCTION public.trg_audit();


--
-- Name: maintenance_schedule trg_audit_maintenance_schedule; Type: TRIGGER; Schema: public; Owner: toirprof
--

CREATE TRIGGER trg_audit_maintenance_schedule AFTER INSERT OR DELETE OR UPDATE ON public.maintenance_schedule FOR EACH ROW EXECUTE FUNCTION public.trg_audit();


--
-- Name: materials trg_audit_materials; Type: TRIGGER; Schema: public; Owner: toirprof
--

CREATE TRIGGER trg_audit_materials AFTER INSERT OR DELETE OR UPDATE ON public.materials FOR EACH ROW EXECUTE FUNCTION public.trg_audit();


--
-- Name: work_order_materials trg_audit_work_order_materials; Type: TRIGGER; Schema: public; Owner: toirprof
--

CREATE TRIGGER trg_audit_work_order_materials AFTER INSERT OR DELETE OR UPDATE ON public.work_order_materials FOR EACH ROW EXECUTE FUNCTION public.trg_audit();


--
-- Name: work_orders trg_audit_work_orders; Type: TRIGGER; Schema: public; Owner: toirprof
--

CREATE TRIGGER trg_audit_work_orders AFTER INSERT OR DELETE OR UPDATE ON public.work_orders FOR EACH ROW EXECUTE FUNCTION public.trg_audit();


--
-- Name: equipment trg_equipment_status_guard; Type: TRIGGER; Schema: public; Owner: toirprof
--

CREATE TRIGGER trg_equipment_status_guard BEFORE UPDATE ON public.equipment FOR EACH ROW EXECUTE FUNCTION public.trg_equipment_status_guard();


--
-- Name: equipment trg_equipment_status_history; Type: TRIGGER; Schema: public; Owner: toirprof
--

CREATE TRIGGER trg_equipment_status_history AFTER INSERT OR UPDATE OF status ON public.equipment FOR EACH ROW EXECUTE FUNCTION public.trg_equipment_status_history();


--
-- Name: equipment trg_equipment_updated_at; Type: TRIGGER; Schema: public; Owner: toirprof
--

CREATE TRIGGER trg_equipment_updated_at BEFORE UPDATE ON public.equipment FOR EACH ROW EXECUTE FUNCTION public.trg_set_updated_at();


--
-- Name: maintenance_schedule trg_maintenance_schedule_updated_at; Type: TRIGGER; Schema: public; Owner: toirprof
--

CREATE TRIGGER trg_maintenance_schedule_updated_at BEFORE UPDATE ON public.maintenance_schedule FOR EACH ROW EXECUTE FUNCTION public.trg_set_updated_at();


--
-- Name: materials trg_materials_updated_at; Type: TRIGGER; Schema: public; Owner: toirprof
--

CREATE TRIGGER trg_materials_updated_at BEFORE UPDATE ON public.materials FOR EACH ROW EXECUTE FUNCTION public.trg_set_updated_at();


--
-- Name: users trg_users_birth_date_check; Type: TRIGGER; Schema: public; Owner: toirprof
--

CREATE TRIGGER trg_users_birth_date_check BEFORE INSERT OR UPDATE OF birth_date ON public.users FOR EACH ROW EXECUTE FUNCTION public.trg_users_birth_date_check();


--
-- Name: users trg_users_no_delete; Type: TRIGGER; Schema: public; Owner: toirprof
--

CREATE TRIGGER trg_users_no_delete BEFORE DELETE ON public.users FOR EACH ROW EXECUTE FUNCTION public.trg_users_no_delete();


--
-- Name: users trg_users_updated_at; Type: TRIGGER; Schema: public; Owner: toirprof
--

CREATE TRIGGER trg_users_updated_at BEFORE UPDATE ON public.users FOR EACH ROW EXECUTE FUNCTION public.trg_set_updated_at();


--
-- Name: work_order_materials trg_wom_stock_apply; Type: TRIGGER; Schema: public; Owner: toirprof
--

CREATE TRIGGER trg_wom_stock_apply AFTER INSERT OR DELETE OR UPDATE ON public.work_order_materials FOR EACH ROW EXECUTE FUNCTION public.trg_wom_stock_apply();


--
-- Name: work_order_materials trg_wom_stock_check; Type: TRIGGER; Schema: public; Owner: toirprof
--

CREATE TRIGGER trg_wom_stock_check BEFORE INSERT OR UPDATE ON public.work_order_materials FOR EACH ROW EXECUTE FUNCTION public.trg_wom_stock_check();


--
-- Name: work_orders trg_work_order_crew_overlap; Type: TRIGGER; Schema: public; Owner: toirprof
--

CREATE TRIGGER trg_work_order_crew_overlap BEFORE INSERT OR UPDATE OF crew_id, planned_start, planned_end, status ON public.work_orders FOR EACH ROW EXECUTE FUNCTION public.trg_work_order_crew_overlap();


--
-- Name: work_orders trg_work_order_dates_guard; Type: TRIGGER; Schema: public; Owner: toirprof
--

CREATE TRIGGER trg_work_order_dates_guard BEFORE INSERT OR UPDATE ON public.work_orders FOR EACH ROW EXECUTE FUNCTION public.trg_work_order_dates_guard();


--
-- Name: work_orders trg_work_order_number; Type: TRIGGER; Schema: public; Owner: toirprof
--

CREATE TRIGGER trg_work_order_number BEFORE INSERT ON public.work_orders FOR EACH ROW EXECUTE FUNCTION public.trg_work_order_number();


--
-- Name: work_orders trg_work_order_status_transition; Type: TRIGGER; Schema: public; Owner: toirprof
--

CREATE TRIGGER trg_work_order_status_transition BEFORE UPDATE OF status ON public.work_orders FOR EACH ROW EXECUTE FUNCTION public.trg_work_order_status_transition();


--
-- Name: work_orders trg_work_orders_updated_at; Type: TRIGGER; Schema: public; Owner: toirprof
--

CREATE TRIGGER trg_work_orders_updated_at BEFORE UPDATE ON public.work_orders FOR EACH ROW EXECUTE FUNCTION public.trg_set_updated_at();


--
-- Name: crew_members fk_crew_members_crew; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.crew_members
    ADD CONSTRAINT fk_crew_members_crew FOREIGN KEY (crew_id) REFERENCES public.crews(id) ON DELETE CASCADE;


--
-- Name: crew_members fk_crew_members_user; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.crew_members
    ADD CONSTRAINT fk_crew_members_user FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: crews fk_crews_workshop; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.crews
    ADD CONSTRAINT fk_crews_workshop FOREIGN KEY (workshop_id) REFERENCES public.workshops(id) ON DELETE SET NULL;


--
-- Name: equipment fk_equipment_created_by; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.equipment
    ADD CONSTRAINT fk_equipment_created_by FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: equipment fk_equipment_updated_by; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.equipment
    ADD CONSTRAINT fk_equipment_updated_by FOREIGN KEY (updated_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: equipment fk_equipment_workshop; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.equipment
    ADD CONSTRAINT fk_equipment_workshop FOREIGN KEY (workshop_id) REFERENCES public.workshops(id) ON DELETE RESTRICT;


--
-- Name: equipment_status_history fk_esh_equipment; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.equipment_status_history
    ADD CONSTRAINT fk_esh_equipment FOREIGN KEY (equipment_id) REFERENCES public.equipment(id) ON DELETE CASCADE;


--
-- Name: equipment_status_history fk_esh_user; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.equipment_status_history
    ADD CONSTRAINT fk_esh_user FOREIGN KEY (changed_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: operation_log fk_operation_log_user; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.operation_log
    ADD CONSTRAINT fk_operation_log_user FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: maintenance_schedule fk_schedule_crew; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.maintenance_schedule
    ADD CONSTRAINT fk_schedule_crew FOREIGN KEY (crew_id) REFERENCES public.crews(id) ON DELETE SET NULL;


--
-- Name: maintenance_schedule fk_schedule_equipment; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.maintenance_schedule
    ADD CONSTRAINT fk_schedule_equipment FOREIGN KEY (equipment_id) REFERENCES public.equipment(id) ON DELETE CASCADE;


--
-- Name: maintenance_schedule fk_schedule_type; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.maintenance_schedule
    ADD CONSTRAINT fk_schedule_type FOREIGN KEY (maintenance_type_id) REFERENCES public.maintenance_types(id) ON DELETE RESTRICT;


--
-- Name: maintenance_schedule fk_schedule_work_order; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.maintenance_schedule
    ADD CONSTRAINT fk_schedule_work_order FOREIGN KEY (work_order_id) REFERENCES public.work_orders(id) ON DELETE SET NULL;


--
-- Name: users fk_users_role; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT fk_users_role FOREIGN KEY (role_id) REFERENCES public.roles(id) ON DELETE RESTRICT;


--
-- Name: users fk_users_workshop; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT fk_users_workshop FOREIGN KEY (workshop_id) REFERENCES public.workshops(id) ON DELETE SET NULL;


--
-- Name: work_orders fk_wo_assigned_to; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.work_orders
    ADD CONSTRAINT fk_wo_assigned_to FOREIGN KEY (assigned_to) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: work_orders fk_wo_created_by; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.work_orders
    ADD CONSTRAINT fk_wo_created_by FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: work_orders fk_wo_crew; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.work_orders
    ADD CONSTRAINT fk_wo_crew FOREIGN KEY (crew_id) REFERENCES public.crews(id) ON DELETE SET NULL;


--
-- Name: work_orders fk_wo_equipment; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.work_orders
    ADD CONSTRAINT fk_wo_equipment FOREIGN KEY (equipment_id) REFERENCES public.equipment(id) ON DELETE RESTRICT;


--
-- Name: work_orders fk_wo_schedule; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.work_orders
    ADD CONSTRAINT fk_wo_schedule FOREIGN KEY (schedule_id) REFERENCES public.maintenance_schedule(id) ON DELETE SET NULL;


--
-- Name: work_orders fk_wo_type; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.work_orders
    ADD CONSTRAINT fk_wo_type FOREIGN KEY (maintenance_type_id) REFERENCES public.maintenance_types(id) ON DELETE RESTRICT;


--
-- Name: work_order_materials fk_wom_material; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.work_order_materials
    ADD CONSTRAINT fk_wom_material FOREIGN KEY (material_id) REFERENCES public.materials(id) ON DELETE RESTRICT;


--
-- Name: work_order_materials fk_wom_work_order; Type: FK CONSTRAINT; Schema: public; Owner: toirprof
--

ALTER TABLE ONLY public.work_order_materials
    ADD CONSTRAINT fk_wom_work_order FOREIGN KEY (work_order_id) REFERENCES public.work_orders(id) ON DELETE CASCADE;


--
-- PostgreSQL database dump complete
--

\unrestrict Y4THOldOEsLb7nNVaI8nHQsDp9ulUqqn5amGca0zjdsr4YoS5DQGNwecOuuAV8g

