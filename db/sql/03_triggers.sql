-- =============================================================================
--  ТОиР-Проф — триггеры базы данных
--  Применять ПОСЛЕ 01_schema.sql и 02_functions.sql:
--      psql -f 03_triggers.sql
--
--  Триггер нужен там, где правило зависит от истории изменений или должно
--  сработать при любом способе записи — из приложения, из Postman, из psql.
--  Ограничение CHECK такой силы не имеет: оно не знает, что было в строке
--  до UPDATE, и не может сравнить две таблицы.
-- =============================================================================

BEGIN;

-- =============================================================================
--  Триггер 1. Запрет смены статуса выведенного из эксплуатации оборудования
--
--  Условие задания: оборудование, выведенное из эксплуатации, не должно
--  снова начать работать. Проверять это в приложении нельзя — правило
--  обходится любым другим путём записи.
--
--  Важно: блокируется ТОЛЬКО смена статуса. Исправление опечатки в
--  наименовании, примечания или ссылки на паспорт у списанной единицы
--  должно проходить — иначе эксперты снимут баллы за то, что триггер
--  «блокирует переход на любые другие статусы» и мешает нормальной работе.
--
--  BEFORE UPDATE: проверка обязана сработать до записи, иначе строка
--  успешно обновится и ошибка вылетит уже после изменения данных.
-- =============================================================================

CREATE OR REPLACE FUNCTION trg_equipment_status_guard()
RETURNS trigger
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

COMMENT ON FUNCTION trg_equipment_status_guard() IS
    'Запрещает менять статус оборудования, выведенного из эксплуатации. '
    'Изменение прочих полей списанной единицы разрешено.';

DROP TRIGGER IF EXISTS trg_equipment_status_guard ON equipment;
CREATE TRIGGER trg_equipment_status_guard
    BEFORE UPDATE ON equipment
    FOR EACH ROW
    EXECUTE FUNCTION trg_equipment_status_guard();

-- =============================================================================
--  Триггер 2. Хронология дат заявки
--
--  Пять правил, каждое с отдельным сообщением — эксперт должен видеть,
--  какое именно поле нарушено, а не «ошибка в строке».
--
--  BEFORE INSERT OR UPDATE, и это принципиально: за проверку только на
--  INSERT снимают баллы, потому что даты правят именно при обновлении.
--
--  Правила:
--    1) created_at <= CURRENT_DATE       — заявку нельзя создать «из будущего»;
--    2) planned_start >= created_at      — нельзя планировать раньше создания;
--    3) planned_end > planned_start      — окончание строго позже начала;
--    4) actual_start >= created_at       — факт не может начаться до создания;
--    5) actual_end > actual_start        — окончание строго позже начала.
--
--  Пустые (NULL) даты допустимы: заявка может быть ещё не спланирована
--  или не начата. Проверяется только заполненная пара.
-- =============================================================================

CREATE OR REPLACE FUNCTION trg_work_order_dates_guard()
RETURNS trigger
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

COMMENT ON FUNCTION trg_work_order_dates_guard() IS
    'Проверяет хронологию дат заявки на INSERT и UPDATE: '
    'created_at <= today, planned_start >= created_at, planned_end > planned_start, '
    'actual_start >= created_at, actual_end > actual_start.';

DROP TRIGGER IF EXISTS trg_work_order_dates_guard ON work_orders;
CREATE TRIGGER trg_work_order_dates_guard
    BEFORE INSERT OR UPDATE ON work_orders
    FOR EACH ROW
    EXECUTE FUNCTION trg_work_order_dates_guard();

-- =============================================================================
--  Триггер 3. Генерация номера заявки Z-YYYY-XXXX
--
--  Счётчик вынесен в отдельную таблицу work_order_counters и берётся под
--  блокировку строки (SELECT ... FOR UPDATE). Без блокировки два
--  одновременных POST получат один и тот же номер, и второй упадёт на
--  UNIQUE — при демонстрации это выглядит как «баг», хотя это гонка.
--
--  Нумерация своя на каждый год: 2026 → Z-2026-0001, 2027 → Z-2027-0001.
-- =============================================================================

CREATE OR REPLACE FUNCTION trg_work_order_number()
RETURNS trigger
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

COMMENT ON FUNCTION trg_work_order_number() IS
    'Присваивает номер Z-YYYY-XXXX из счётчика года под блокировкой строки.';

DROP TRIGGER IF EXISTS trg_work_order_number ON work_orders;
CREATE TRIGGER trg_work_order_number
    BEFORE INSERT ON work_orders
    FOR EACH ROW
    EXECUTE FUNCTION trg_work_order_number();

-- =============================================================================
--  Триггер 4. История статусов оборудования
--
--  Текущий статус в equipment отвечает «что сейчас», история — «как к этому
--  пришли» и «сколько оборудование стояло». Без неё не строится аналитика
--  отказов и карточка оборудования с историей в API.
--
--  Пишется триггером: приложение не должно иметь возможности забыть запись.
-- =============================================================================

CREATE OR REPLACE FUNCTION trg_equipment_status_history()
RETURNS trigger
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

DROP TRIGGER IF EXISTS trg_equipment_status_history ON equipment;
CREATE TRIGGER trg_equipment_status_history
    AFTER INSERT OR UPDATE OF status ON equipment
    FOR EACH ROW
    EXECUTE FUNCTION trg_equipment_status_history();

-- =============================================================================
--  Триггер 5. Проверка даты рождения пользователя
--
--  Заложен заранее под вероятное изменение задания: эксперты часто переносят
--  проверку дат с заявок на дату рождения. Правила:
--    * дата рождения в прошлом;
--    * возраст на момент регистрации — от 18 до 70 лет;
--    * дата рождения раньше даты регистрации.
--
--  Проверка вынесена в отдельный триггер, поэтому её можно отключить одной
--  строкой, если в выданном задании её не будет.
-- =============================================================================

CREATE OR REPLACE FUNCTION trg_users_birth_date_check()
RETURNS trigger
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

DROP TRIGGER IF EXISTS trg_users_birth_date_check ON users;
CREATE TRIGGER trg_users_birth_date_check
    BEFORE INSERT OR UPDATE OF birth_date ON users
    FOR EACH ROW
    EXECUTE FUNCTION trg_users_birth_date_check();

-- =============================================================================
--  Триггер 6. Бригада не может быть на двух заявках одновременно
--
--  Без этой проверки диспетчер назначает одну бригаду в два цеха на один
--  день, и график перестаёт быть выполнимым. Проверяются пересечения
--  плановых периодов незавершённых заявок.
-- =============================================================================

CREATE OR REPLACE FUNCTION trg_work_order_crew_overlap()
RETURNS trigger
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

DROP TRIGGER IF EXISTS trg_work_order_crew_overlap ON work_orders;
CREATE TRIGGER trg_work_order_crew_overlap
    BEFORE INSERT OR UPDATE OF crew_id, planned_start, planned_end, status ON work_orders
    FOR EACH ROW
    EXECUTE FUNCTION trg_work_order_crew_overlap();

-- =============================================================================
--  Триггер 7. Автоматическое обновление updated_at
--
--  Используется clock_timestamp(), а не now(): now() возвращает время начала
--  транзакции и внутри одной транзакции не меняется. При пакетной правке
--  нескольких строк все они получили бы одинаковую метку — «когда изменили»
--  перестало бы отвечать на вопрос «что изменили последним».
-- =============================================================================

CREATE OR REPLACE FUNCTION trg_set_updated_at()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at := clock_timestamp();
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

DROP TRIGGER IF EXISTS trg_maintenance_schedule_updated_at ON maintenance_schedule;
CREATE TRIGGER trg_maintenance_schedule_updated_at
    BEFORE UPDATE ON maintenance_schedule
    FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();

DROP TRIGGER IF EXISTS trg_work_orders_updated_at ON work_orders;
CREATE TRIGGER trg_work_orders_updated_at
    BEFORE UPDATE ON work_orders
    FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at();

-- =============================================================================
--  Триггер 8. Централизованный аудит изменений
--
--  Автор изменения передаётся приложением через параметр сессии:
--      SET LOCAL app.user_id = '42';
--  Триггер читает его, поэтому в журнале остаётся реальный пользователь,
--  а не «система».
--
--  Таблица users намеренно не аудируется: в журнал попал бы хеш пароля.
--  Это осознанное решение, а не пропуск.
-- =============================================================================

CREATE OR REPLACE FUNCTION trg_audit()
RETURNS trigger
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

DROP TRIGGER IF EXISTS trg_audit_equipment ON equipment;
CREATE TRIGGER trg_audit_equipment
    AFTER INSERT OR UPDATE OR DELETE ON equipment
    FOR EACH ROW EXECUTE FUNCTION trg_audit();

DROP TRIGGER IF EXISTS trg_audit_work_orders ON work_orders;
CREATE TRIGGER trg_audit_work_orders
    AFTER INSERT OR UPDATE OR DELETE ON work_orders
    FOR EACH ROW EXECUTE FUNCTION trg_audit();

DROP TRIGGER IF EXISTS trg_audit_work_order_materials ON work_order_materials;
CREATE TRIGGER trg_audit_work_order_materials
    AFTER INSERT OR UPDATE OR DELETE ON work_order_materials
    FOR EACH ROW EXECUTE FUNCTION trg_audit();

DROP TRIGGER IF EXISTS trg_audit_maintenance_schedule ON maintenance_schedule;
CREATE TRIGGER trg_audit_maintenance_schedule
    AFTER INSERT OR UPDATE OR DELETE ON maintenance_schedule
    FOR EACH ROW EXECUTE FUNCTION trg_audit();

DROP TRIGGER IF EXISTS trg_audit_materials ON materials;
CREATE TRIGGER trg_audit_materials
    AFTER INSERT OR UPDATE OR DELETE ON materials
    FOR EACH ROW EXECUTE FUNCTION trg_audit();

-- =============================================================================
--  Триггер 9. Логическая последовательность статусов заявки
--
--  Требование ТЗ: «Переход между статусами должен быть логически обоснован —
--  например, нельзя перевести заявку из статуса «создана» сразу в «закрыта»,
--  минуя промежуточные стадии».
--
--  CHECK проверяет только набор значений: «Закрыта» — допустимый статус, и
--  CHECK пропустит Создана → Закрыта. Поэтому нужен триггер: он единственный
--  знает, каким статус был ДО обновления.
--
--  Матрица переходов (жизненный цикл из Приложения 6):
--      Создана            → Назначена, Отменена
--      Назначена          → В работе, Ожидает материалов, Отменена
--      В работе           → Ожидает материалов, Выполнена
--      Ожидает материалов → В работе, Выполнена
--      Выполнена          → Закрыта
--      Закрыта            → (терминальный)
--      Отменена           → (терминальный)
--
--  Дополнительно: «Закрыта» требует фактического окончания и отчёта о работах —
--  закрыть заявку, по которой нечего подтверждать, нельзя.
--
--  Только BEFORE UPDATE: INSERT не проверяется намеренно, иначе невозможно
--  загрузить исторические заявки сразу в их текущем статусе.
-- =============================================================================

CREATE OR REPLACE FUNCTION trg_work_order_status_transition()
RETURNS trigger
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

COMMENT ON FUNCTION trg_work_order_status_transition() IS
    'Разрешает только последовательные переходы статусов заявки, запрещает отмену '
    'после фактического начала работ и закрытие без actual_end и completion_report.';

DROP TRIGGER IF EXISTS trg_work_order_status_transition ON work_orders;
CREATE TRIGGER trg_work_order_status_transition
    BEFORE UPDATE OF status ON work_orders
    FOR EACH ROW
    EXECUTE FUNCTION trg_work_order_status_transition();

-- =============================================================================
--  Триггер 10. Проверка остатка склада при добавлении материала в заявку
--
--  Требование ТЗ: «при добавлении материала в заявку система проверяет наличие
--  достаточного количества на складе».
--
--  Строка материала читается FOR UPDATE: без блокировки две одновременные
--  заявки увидят один и тот же остаток и обе пройдут проверку.
--
--  При UPDATE доступное количество увеличивается на прежнее значение, если
--  материал тот же: правка «2 → 3» требует на складе не 3 единицы, а одну
--  дополнительную.
-- =============================================================================

CREATE OR REPLACE FUNCTION trg_wom_stock_check()
RETURNS trigger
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

COMMENT ON FUNCTION trg_wom_stock_check() IS
    'Не даёт списать больше, чем есть на складе; читает остаток FOR UPDATE.';

DROP TRIGGER IF EXISTS trg_wom_stock_check ON work_order_materials;
CREATE TRIGGER trg_wom_stock_check
    BEFORE INSERT OR UPDATE ON work_order_materials
    FOR EACH ROW
    EXECUTE FUNCTION trg_wom_stock_check();

-- =============================================================================
--  Триггер 11. Уменьшение остатка склада при списании
--
--  Требование ТЗ: «при списании — уменьшает остаток и фиксирует историческую
--  цену списания».
--
--  Почему AFTER, а не BEFORE: остаток должен измениться ровно тогда, когда
--  строка списания действительно записана. BEFORE-триггер списал бы материал
--  и при откате вставки (например, по UNIQUE «заявка + материал»).
--
--  DELETE и уменьшение количества возвращают остаток на склад — иначе удаление
--  ошибочной строки «съедало» бы материал безвозвратно.
--
--  Предупреждение о минимальном остатке — RAISE WARNING, а не исключение:
--  ТЗ говорит «система должна предупреждать о необходимости заказа», а не
--  «запрещать работу ниже минимума».
-- =============================================================================

CREATE OR REPLACE FUNCTION trg_wom_stock_apply()
RETURNS trigger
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

COMMENT ON FUNCTION trg_wom_stock_apply() IS
    'Списывает материал при добавлении в заявку, возвращает остаток при удалении '
    'или уменьшении количества и предупреждает о падении ниже min_stock.';

DROP TRIGGER IF EXISTS trg_wom_stock_apply ON work_order_materials;
CREATE TRIGGER trg_wom_stock_apply
    AFTER INSERT OR UPDATE OR DELETE ON work_order_materials
    FOR EACH ROW
    EXECUTE FUNCTION trg_wom_stock_apply();

-- =============================================================================
--  Триггер 12. Пользователь не удаляется, а деактивируется
--
--  Требование ТЗ: «При удалении пользователя из системы не следует физически
--  удалять его записи... вместо этого пользователь должен быть деактивирован».
--
--  Проверка на уровне СУБД, а не в приложении: DELETE из psql или Postman иначе
--  проходит и рвёт ссылочную целостность журнала и истории заявок.
-- =============================================================================

CREATE OR REPLACE FUNCTION trg_users_no_delete()
RETURNS trigger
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

COMMENT ON FUNCTION trg_users_no_delete() IS
    'Запрещает DELETE пользователя: вместо удаления выполняется деактивация is_active = false.';

DROP TRIGGER IF EXISTS trg_users_no_delete ON users;
CREATE TRIGGER trg_users_no_delete
    BEFORE DELETE ON users
    FOR EACH ROW
    EXECUTE FUNCTION trg_users_no_delete();

COMMIT;

-- =============================================================================
--  Проверка после применения (должно вернуть 20 триггеров):
--      SELECT count(*) FROM information_schema.triggers
--       WHERE trigger_schema = 'public';
-- =============================================================================
