-- =============================================================================
--  ТОиР-Проф — тестовые данные
--  Применять ПОСЛЕ 01_schema.sql, 02_functions.sql, 03_triggers.sql:
--      psql -f 04_seed.sql
--
--  Данные взяты из Приложения 6 (описание предметной области):
--  АО «ПМЗ», 3 цеха, 15 единиц оборудования EQ-001…EQ-015,
--  10 материалов М-001…М-010, график плановых ТО на 2027 год (18 записей).
--
--  Скрипт рассчитан на ПУСТУЮ базу. Повторный запуск вызовет конфликты
--  UNIQUE — это защита от двойного наполнения, а не ошибка.
--
--  Номера заявок заданы явно (Z-ГГГГ-ХХХХ), поэтому в конце скрипта
--  счётчики выставляются в актуальное состояние: иначе следующая заявка,
--  созданная из приложения, получит уже занятый номер.
-- =============================================================================

BEGIN;

-- =============================================================================
-- 1. Роли (5 значений из задания)
-- =============================================================================

INSERT INTO roles (code, name, description) VALUES
    ('admin',        'Администратор',    'Полный доступ, управление пользователями и справочниками'),
    ('manager',      'Руководитель',     'Просмотр аналитики и отчётов по всем цехам'),
    ('engineer',     'Инженер по ТОиР',  'Планирование ТО, нормативы, анализ эффективности'),
    ('master',       'Мастер цеха',      'Заявки своего цеха, назначение бригад, списание материалов'),
    ('crew_member',  'Член бригады',     'Выполнение работ, отчёт о выполнении');

-- =============================================================================
-- 2. Цеха
-- =============================================================================

INSERT INTO workshops (code, name) VALUES
    ('МСЦ', 'Механосборочный цех'),
    ('СТЦ', 'Сварочно-термический цех'),
    ('ЭТЦ', 'Электротехнический цех');

-- =============================================================================
-- 3. Пользователи
--
--  Пароль во всех учётных записях тестового набора — «toirprof».
--  Хеш bcrypt фиксированный ($2b$11$, cost 11, сгенерирован
--  bcrypt.hashpw(b"toirprof", bcrypt.gensalt(11))): это демонстрационные
--  данные, а не продакшен. Одинаковый хеш у всех учётных записей — осознанное
--  упрощение seed: вход работает сразу после применения скрипта.
-- =============================================================================

INSERT INTO users (email, phone, last_name, first_name, middle_name,
                   password_hash, role_id, workshop_id, birth_date)
VALUES
    -- Администратор и руководство
    ('admin@pmz.ru',      '+79001000001', 'Егоров',     'Александр', 'Анатольевич',
     '$2b$11$.QkuVn4jfF973bJ5WNfZxOQ3RCCx2Kf8hJ.1ql8b8BRS6g.3jfn9K', (SELECT id FROM roles WHERE code = 'admin'),   NULL, DATE '1972-04-18'),
    ('gromov@pmz.ru',     '+79001000002', 'Громов',     'Виктор',    'Валентинович',
     '$2b$11$.QkuVn4jfF973bJ5WNfZxOQ3RCCx2Kf8hJ.1ql8b8BRS6g.3jfn9K', (SELECT id FROM roles WHERE code = 'manager'), NULL, DATE '1969-11-02'),

    -- Инженеры по ТОиР
    ('belov@pmz.ru',      '+79001000003', 'Белов',      'Игорь',     'Алексеевич',
     '$2b$11$.QkuVn4jfF973bJ5WNfZxOQ3RCCx2Kf8hJ.1ql8b8BRS6g.3jfn9K', (SELECT id FROM roles WHERE code = 'engineer'), NULL, DATE '1985-02-27'),
    ('zaytsev@pmz.ru',    '+79001000004', 'Зайцев',     'Пётр',      'Николаевич',
     '$2b$11$.QkuVn4jfF973bJ5WNfZxOQ3RCCx2Kf8hJ.1ql8b8BRS6g.3jfn9K', (SELECT id FROM roles WHERE code = 'engineer'), NULL, DATE '1988-07-14'),

    -- Мастера цехов: по одному на цех
    ('ivanov@pmz.ru',     '+79001000005', 'Иванов',     'Иван',      'Иванович',
     '$2b$11$.QkuVn4jfF973bJ5WNfZxOQ3RCCx2Kf8hJ.1ql8b8BRS6g.3jfn9K', (SELECT id FROM roles WHERE code = 'master'),
     (SELECT id FROM workshops WHERE code = 'МСЦ'), DATE '1980-03-09'),
    ('petrov@pmz.ru',     '+79001000006', 'Петров',     'Пётр',      'Петрович',
     '$2b$11$.QkuVn4jfF973bJ5WNfZxOQ3RCCx2Kf8hJ.1ql8b8BRS6g.3jfn9K', (SELECT id FROM roles WHERE code = 'master'),
     (SELECT id FROM workshops WHERE code = 'СТЦ'), DATE '1978-09-23'),
    ('sidorov@pmz.ru',    '+79001000007', 'Сидоров',    'Сергей',    'Сергеевич',
     '$2b$11$.QkuVn4jfF973bJ5WNfZxOQ3RCCx2Kf8hJ.1ql8b8BRS6g.3jfn9K', (SELECT id FROM roles WHERE code = 'master'),
     (SELECT id FROM workshops WHERE code = 'ЭТЦ'), DATE '1983-12-05'),

    -- Члены бригад
    ('kuznetsov@pmz.ru',  '+79001000008', 'Кузнецов',   'Андрей',    'Викторович',
     '$2b$11$.QkuVn4jfF973bJ5WNfZxOQ3RCCx2Kf8hJ.1ql8b8BRS6g.3jfn9K', (SELECT id FROM roles WHERE code = 'crew_member'), NULL, DATE '1990-06-11'),
    ('morozov@pmz.ru',    '+79001000009', 'Морозов',    'Дмитрий',   'Игоревич',
     '$2b$11$.QkuVn4jfF973bJ5WNfZxOQ3RCCx2Kf8hJ.1ql8b8BRS6g.3jfn9K', (SELECT id FROM roles WHERE code = 'crew_member'), NULL, DATE '1992-01-30'),
    ('volkov@pmz.ru',     '+79001000010', 'Волков',     'Максим',    'Петрович',
     '$2b$11$.QkuVn4jfF973bJ5WNfZxOQ3RCCx2Kf8hJ.1ql8b8BRS6g.3jfn9K', (SELECT id FROM roles WHERE code = 'crew_member'), NULL, DATE '1987-08-19'),
    ('sokolov@pmz.ru',    '+79001000011', 'Соколов',    'Николай',   'Андреевич',
     '$2b$11$.QkuVn4jfF973bJ5WNfZxOQ3RCCx2Kf8hJ.1ql8b8BRS6g.3jfn9K', (SELECT id FROM roles WHERE code = 'crew_member'), NULL, DATE '1995-05-03'),
    ('popov@pmz.ru',      '+79001000012', 'Попов',      'Алексей',   'Сергеевич',
     '$2b$11$.QkuVn4jfF973bJ5WNfZxOQ3RCCx2Kf8hJ.1ql8b8BRS6g.3jfn9K', (SELECT id FROM roles WHERE code = 'crew_member'), NULL, DATE '1991-10-22'),
    ('lebedev@pmz.ru',    '+79001000013', 'Лебедев',    'Роман',     'Владимирович',
     '$2b$11$.QkuVn4jfF973bJ5WNfZxOQ3RCCx2Kf8hJ.1ql8b8BRS6g.3jfn9K', (SELECT id FROM roles WHERE code = 'crew_member'), NULL, DATE '1993-04-07'),
    ('novikov@pmz.ru',    '+79001000014', 'Новиков',    'Евгений',   'Михайлович',
     '$2b$11$.QkuVn4jfF973bJ5WNfZxOQ3RCCx2Kf8hJ.1ql8b8BRS6g.3jfn9K', (SELECT id FROM roles WHERE code = 'crew_member'), NULL, DATE '1989-02-14'),
    ('fedorov@pmz.ru',    '+79001000015', 'Фёдоров',    'Павел',     'Александрович',
     '$2b$11$.QkuVn4jfF973bJ5WNfZxOQ3RCCx2Kf8hJ.1ql8b8BRS6g.3jfn9K', (SELECT id FROM roles WHERE code = 'crew_member'), NULL, DATE '1994-09-28'),
    ('orlov@pmz.ru',      '+79001000016', 'Орлов',      'Кирилл',    'Денисович',
     '$2b$11$.QkuVn4jfF973bJ5WNfZxOQ3RCCx2Kf8hJ.1ql8b8BRS6g.3jfn9K', (SELECT id FROM roles WHERE code = 'crew_member'), NULL, DATE '1996-07-16');

-- =============================================================================
-- 4. Виды ТОиР (6 значений из Приложения 6, раздел 4.1)
--
--  interval_days = NULL у ТР и КР: они выполняются «по факту отказа» или
--  «по факту износа», календарной периодичности у них нет.
-- =============================================================================

INSERT INTO maintenance_types (code, name, description, interval_days,
                               interval_hours, planned_duration_hours, requires_shutdown)
VALUES
    ('TO-1', 'Ежемесячное ТО',  'Визуальный осмотр, проверка креплений, смазка, контроль температуры и вибрации, замена расходников', 30,  NULL, 4.00, true),
    ('TO-2', 'Квартальное ТО',  'Углублённая диагностика, замеры зазоров, проверка электрооборудования, замена быстроизнашивающихся деталей', 90,  NULL, 8.00, true),
    ('TO-3', 'Полугодовое ТО',  'Полное ТО с частичной разборкой, дефектовка узлов, ремонт мелких неисправностей, калибровка', 180, NULL, 16.00, true),
    ('TO-4', 'Годовое ТО',      'Капитальное ТО с полной разборкой, заменой изношенных деталей, обновлением ПО и испытаниями', 365, NULL, 32.00, true),
    ('TP',   'Текущий ремонт',  'Устранение внезапных отказов, замена вышедших из строя узлов и деталей', NULL, NULL, 8.00, true),
    ('KR',   'Капитальный ремонт', 'Полное восстановление ресурса с заменой базовых деталей, модернизация', NULL, NULL, 120.00, true);

-- =============================================================================
-- 5. Оборудование (15 единиц из Приложения 6 + 1 списанная для демонстрации)
--
--  commission_date — дата ввода в эксплуатацию по акту,
--  start_date      — дата фактического начала работы (позже акта).
--  EQ-016 добавлена намеренно: без списанной единицы нечего показать
--  при демонстрации триггера запрета смены статуса.
-- =============================================================================

INSERT INTO equipment (inventory_number, name, model, serial_number, manufacturer,
                       workshop_id, commission_date, start_date, decommission_date,
                       status, criticality, warranty_until, notes)
VALUES
    -- Механосборочный цех
    ('EQ-001', 'Токарно-винторезный станок', '16К20',  '16K20-2018-0417', 'Станкозавод «Красный пролетарий»',
     (SELECT id FROM workshops WHERE code = 'МСЦ'), DATE '2018-03-15', DATE '2018-03-26', NULL,
     'В работе', 1, DATE '2021-03-15', 'Основное производственное ядро цеха'),
    ('EQ-002', 'Вертикально-фрезерный станок', '6Р13Ф3', '6R13F3-2019-1122', 'Гомельский станкостроительный завод',
     (SELECT id FROM workshops WHERE code = 'МСЦ'), DATE '2019-07-20', DATE '2019-08-01', NULL,
     'В работе', 1, DATE '2022-07-20', 'С ЧПУ, требует обновления ПО при TO-4'),
    ('EQ-003', 'Горизонтально-расточной станок', '2М614', '2M614-2017-0903', 'Ивановский станкозавод',
     (SELECT id FROM workshops WHERE code = 'МСЦ'), DATE '2017-11-10', DATE '2017-11-27', NULL,
     'В работе', 2, DATE '2020-11-10', NULL),
    ('EQ-004', 'Круглошлифовальный станок', '3У131М', '3U131M-2020-0214', 'Харьковский станкозавод',
     (SELECT id FROM workshops WHERE code = 'МСЦ'), DATE '2020-04-05', DATE '2020-04-20', NULL,
     'В работе', 2, DATE '2023-04-05', NULL),
    ('EQ-005', 'Координатно-расточной станок', '2Е450', '2E450-2016-0731', 'Ленинградский станкозавод',
     (SELECT id FROM workshops WHERE code = 'МСЦ'), DATE '2016-09-12', DATE '2016-10-03', NULL,
     'В ремонте', 3, NULL, 'Текущий ремонт по заявке Z-2026-0003'),

    -- Сварочно-термический цех
    ('EQ-006', 'Сварочный автомат', 'АДФ-1000', 'ADF1000-2019-0311', 'ООО «Свартех»',
     (SELECT id FROM workshops WHERE code = 'СТЦ'), DATE '2019-02-02', DATE '2019-02-18', NULL,
     'В работе', 2, DATE '2022-02-02', 'Работает в условиях высокой загазованности'),
    ('EQ-007', 'Полуавтомат сварочный', 'ПДГ-500', 'PDG500-2020-0627', 'ООО «Свартех»',
     (SELECT id FROM workshops WHERE code = 'СТЦ'), DATE '2020-05-15', DATE '2020-06-01', NULL,
     'В работе', 3, DATE '2023-05-15', NULL),
    ('EQ-008', 'Печь муфельная', 'СНОЛ-1,6.2,5.2,5/9', 'SNOL-2018-1042', 'ООО «Термотехника»',
     (SELECT id FROM workshops WHERE code = 'СТЦ'), DATE '2018-08-10', DATE '2018-08-24', NULL,
     'В работе', 2, NULL, NULL),
    ('EQ-009', 'Установка ТВЧ-закалки', 'УЗТ-100', 'UZT100-2017-0518', 'ООО «Индуктор»',
     (SELECT id FROM workshops WHERE code = 'СТЦ'), DATE '2017-11-20', DATE '2017-12-06', NULL,
     'В простое', 3, NULL, 'Ожидание поставки термопары, заявка Z-2026-0008'),
    ('EQ-010', 'Сварочный выпрямитель', 'ВДУ-506', 'VDU506-2021-0149', 'ООО «Свартех»',
     (SELECT id FROM workshops WHERE code = 'СТЦ'), DATE '2021-09-05', DATE '2021-09-20', NULL,
     'В работе', 3, DATE '2024-09-05', NULL),

    -- Электротехнический цех
    ('EQ-011', 'Трансформатор силовой', 'ТМ-400/10', 'TM400-2016-0107', 'ОАО «Электросила»',
     (SELECT id FROM workshops WHERE code = 'ЭТЦ'), DATE '2016-01-15', DATE '2016-02-01', NULL,
     'В работе', 1, NULL, 'Высокий износ, эксплуатируется с 2016 года'),
    ('EQ-012', 'Частотный преобразователь', 'АИР-132М4', 'AIR132-2019-0902', 'ООО «Привод-Сервис»',
     (SELECT id FROM workshops WHERE code = 'ЭТЦ'), DATE '2019-08-20', DATE '2019-09-04', NULL,
     'В работе', 2, DATE '2022-08-20', NULL),
    ('EQ-013', 'Электродвигатель асинхронный', '4А250М4У3', '4A250-2020-0318', 'ОАО «Электросила»',
     (SELECT id FROM workshops WHERE code = 'ЭТЦ'), DATE '2020-03-10', DATE '2020-03-24', NULL,
     'В работе', 2, DATE '2023-03-10', NULL),
    ('EQ-014', 'Высоковольтный вводной шкаф', 'ЯКНО-10', 'YAKNO10-2018-1105', 'ООО «Энергощит»',
     (SELECT id FROM workshops WHERE code = 'ЭТЦ'), DATE '2018-11-05', DATE '2018-11-19', NULL,
     'В ремонте', 1, NULL, 'Ремонт после срабатывания защиты'),
    ('EQ-015', 'Система управления конвейером', 'SCADA-2000', 'SCADA2000-2021-1204', 'ООО «АСУ-Про»',
     (SELECT id FROM workshops WHERE code = 'ЭТЦ'), DATE '2021-12-12', DATE '2021-12-27', NULL,
     'В работе', 2, DATE '2024-12-12', 'Требует регулярной проверки изоляции'),

    -- Списанная единица: демонстрация триггера 1
    ('EQ-016', 'Вертикально-сверлильный станок', '2Н135', '2N135-2012-0301', 'Станкозавод «Красный пролетарий»',
     (SELECT id FROM workshops WHERE code = 'МСЦ'), DATE '2012-05-01', DATE '2012-05-21', DATE '2025-12-31',
     'Выведено из эксплуатации', 5, NULL, 'Списан по акту №14 от 31.12.2025, физически изношен');

-- =============================================================================
-- 6. Ремонтные бригады и состав
-- =============================================================================

INSERT INTO crews (code, name, specialty, workshop_id) VALUES
    ('BR-01', 'Бригада №1', 'Механики-ремонтники',        (SELECT id FROM workshops WHERE code = 'МСЦ')),
    ('BR-02', 'Бригада №2', 'Электрики-сварщики',         (SELECT id FROM workshops WHERE code = 'СТЦ')),
    ('BR-03', 'Бригада №3', 'Электромонтёры-схемщики',    (SELECT id FROM workshops WHERE code = 'ЭТЦ'));

INSERT INTO crew_members (crew_id, user_id, joined_at) VALUES
    ((SELECT id FROM crews WHERE code = 'BR-01'), (SELECT id FROM users WHERE email = 'kuznetsov@pmz.ru'), DATE '2020-01-15'),
    ((SELECT id FROM crews WHERE code = 'BR-01'), (SELECT id FROM users WHERE email = 'morozov@pmz.ru'),   DATE '2021-03-01'),
    ((SELECT id FROM crews WHERE code = 'BR-01'), (SELECT id FROM users WHERE email = 'volkov@pmz.ru'),    DATE '2022-09-12'),
    ((SELECT id FROM crews WHERE code = 'BR-02'), (SELECT id FROM users WHERE email = 'sokolov@pmz.ru'),   DATE '2019-06-03'),
    ((SELECT id FROM crews WHERE code = 'BR-02'), (SELECT id FROM users WHERE email = 'popov@pmz.ru'),     DATE '2020-11-17'),
    ((SELECT id FROM crews WHERE code = 'BR-02'), (SELECT id FROM users WHERE email = 'lebedev@pmz.ru'),   DATE '2023-02-06'),
    ((SELECT id FROM crews WHERE code = 'BR-03'), (SELECT id FROM users WHERE email = 'novikov@pmz.ru'),   DATE '2018-04-23'),
    ((SELECT id FROM crews WHERE code = 'BR-03'), (SELECT id FROM users WHERE email = 'fedorov@pmz.ru'),   DATE '2021-10-05'),
    ((SELECT id FROM crews WHERE code = 'BR-03'), (SELECT id FROM users WHERE email = 'orlov@pmz.ru'),     DATE '2024-01-22');

-- =============================================================================
-- 7. Материалы и запасные части (10 позиций из Приложения 6)
--
--  Цены и поставщики добавлены: без них не считается стоимость списания
--  и не строится отчёт «топ-5 материалов по расходу».
--
--  ВНИМАНИЕ к остаткам. Приложение 6 даёт ТЕКУЩИЙ остаток, уже с учётом
--  исторических списаний 2026 года. Но триггер trg_wom_stock_apply уменьшит
--  остаток ещё раз, когда ниже добаляются строки списания. Поэтому здесь
--  указывается остаток «до списаний» = Приложение 6 + расход по разделу 9:
--      М-003 +1, М-004 +2, М-005 +6, М-006 +5,
--      М-008 +2, М-009 +20, М-010 +3.
--  После раздела 9 остатки совпадают с Приложением 6 — это проверяется
--  блоком сверки в конце скрипта.
-- =============================================================================

INSERT INTO materials (sku, name, unit, stock, min_stock, location, price, supplier) VALUES
    ('М-001', 'Масло индустриальное И-20',   'л',   200, 50,  'Склад №3',  185.00, 'ООО «Смазочные материалы»'),
    ('М-002', 'Смазка Литол-24',             'кг',  80,  20,  'Склад №3',  420.00, 'ООО «Смазочные материалы»'),
    ('М-003', 'Фильтр масляный (16К20)',     'шт',  16,  5,   'Склад №1',  650.00, 'ООО «Станкодеталь»'),
    ('М-004', 'Ремень приводной (6Р13Ф3)',   'шт',  12,  3,   'Склад №1', 1450.00, 'ООО «Станкодеталь»'),
    ('М-005', 'Подшипник 6-205',             'шт',  56,  15,  'Склад №2',  380.00, 'ООО «Подшипник-Сервис»'),
    ('М-006', 'Электрод сварочный МР-3',     'кг',  305, 100, 'Склад №4',  210.00, 'ООО «Свартех»'),
    ('М-007', 'Провод ПВС 3х2,5',            'м',   500, 100, 'Склад №2',   95.00, 'ООО «Электрокабель»'),
    ('М-008', 'Термопара ТХК',               'шт',  22,  5,   'Склад №2', 2200.00, 'ООО «Термотехника»'),
    ('М-009', 'Масло трансформаторное',      'л',   170, 50,  'Склад №3',  320.00, 'ООО «Смазочные материалы»'),
    ('М-010', 'Изолента ПВХ',                'рул', 33,  10,  'Склад №2',   75.00, 'ООО «Электрокабель»');

-- =============================================================================
-- 8. Заявки на ремонт и ТО
--
--  created_at задаётся явно: даты создания должны быть раньше плановых
--  и фактических, иначе сработает триггер хронологии. Это же требование
--  делает исторические заявки 2026 года корректными.
-- =============================================================================

INSERT INTO work_orders (number, order_type, equipment_id, maintenance_type_id, crew_id,
                         created_by, priority, status, title, description, failure_reason,
                         planned_start, planned_end, actual_start, actual_end,
                         completion_report, created_at)
VALUES
    -- ---- 2026 год: закрытые и выполненные заявки (дают данные для аналитики)
    ('Z-2026-0001', 'Аварийная',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
     (SELECT id FROM maintenance_types WHERE code = 'TP'),
     (SELECT id FROM crews WHERE code = 'BR-01'),
     (SELECT id FROM users WHERE email = 'ivanov@pmz.ru'),
     'Высокий', 'Закрыта',
     'Обрыв ремня привода станка 16К20',
     'При работе станка оборвался ремень привода, заклинило шпиндель. Требовалась замена ремня и ревизия шпинделя.',
     'Износ ремня, превышение срока эксплуатации на 20%',
     DATE '2026-03-02', DATE '2026-03-05',
     TIMESTAMPTZ '2026-03-02 08:00+03', TIMESTAMPTZ '2026-03-04 14:30+03',
     'Ремень заменён, шпиндель отревизирован, биение в норме. Станок введён в работу.',
     TIMESTAMPTZ '2026-03-02 07:40+03'),

    ('Z-2026-0002', 'Плановая',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-002'),
     (SELECT id FROM maintenance_types WHERE code = 'TO-1'),
     (SELECT id FROM crews WHERE code = 'BR-01'),
     (SELECT id FROM users WHERE email = 'belov@pmz.ru'),
     'Средний', 'Выполнена',
     'TO-1 вертикально-фрезерного станка 6Р13Ф3',
     'Ежемесячное ТО по графику: осмотр, смазка, контроль вибрации.',
     NULL,
     DATE '2026-01-25', DATE '2026-01-26',
     TIMESTAMPTZ '2026-01-25 09:00+03', TIMESTAMPTZ '2026-01-25 13:00+03',
     'Зазоры в норме, смазка выполнена, вибрация 2,1 мм/с.',
     TIMESTAMPTZ '2026-01-15 10:00+03'),

    ('Z-2026-0003', 'Текущая',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-005'),
     (SELECT id FROM maintenance_types WHERE code = 'TP'),
     (SELECT id FROM crews WHERE code = 'BR-01'),
     (SELECT id FROM users WHERE email = 'ivanov@pmz.ru'),
     'Средний', 'Закрыта',
     'Ремонт координатно-расточного станка 2Е450',
     'Повышенный люфт по оси X, требуется регулировка и замена подшипников.',
     'Естественный износ направляющих',
     DATE '2026-04-11', DATE '2026-04-13',
     TIMESTAMPTZ '2026-04-11 08:00+03', TIMESTAMPTZ '2026-04-14 16:00+03',
     'Подшипники заменены, люфт устранён, станок проверен на тестовой детали.',
     TIMESTAMPTZ '2026-04-10 09:15+03'),

    ('Z-2026-0004', 'Аварийная',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-006'),
     (SELECT id FROM maintenance_types WHERE code = 'TP'),
     (SELECT id FROM crews WHERE code = 'BR-02'),
     (SELECT id FROM users WHERE email = 'petrov@pmz.ru'),
     'Критический', 'Закрыта',
     'Отказ сварочного автомата АДФ-1000',
     'Автомат отключился под нагрузкой, повторный пуск невозможен. Требовалась замена силового блока.',
     'Перегрузка сварочного автомата',
     DATE '2026-02-03', DATE '2026-02-05',
     TIMESTAMPTZ '2026-02-03 10:00+03', TIMESTAMPTZ '2026-02-04 09:00+03',
     'Силовой блок заменён, автомат испытан на контрольных швах.',
     TIMESTAMPTZ '2026-02-03 09:30+03'),

    ('Z-2026-0005', 'Плановая',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-008'),
     (SELECT id FROM maintenance_types WHERE code = 'TO-2'),
     (SELECT id FROM crews WHERE code = 'BR-02'),
     (SELECT id FROM users WHERE email = 'zaytsev@pmz.ru'),
     'Средний', 'Выполнена',
     'TO-2 муфельной печи СНОЛ',
     'Квартальное ТО: проверка спиралей, замена термопары, калибровка.',
     NULL,
     DATE '2026-02-15', DATE '2026-02-16',
     TIMESTAMPTZ '2026-02-15 09:00+03', TIMESTAMPTZ '2026-02-15 14:00+03',
     'Термопара заменена, погрешность 1,5 °C при допуске 3 °C.',
     TIMESTAMPTZ '2026-02-01 11:20+03'),

    ('Z-2026-0006', 'Аварийная',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-011'),
     (SELECT id FROM maintenance_types WHERE code = 'TP'),
     (SELECT id FROM crews WHERE code = 'BR-03'),
     (SELECT id FROM users WHERE email = 'sidorov@pmz.ru'),
     'Критический', 'Закрыта',
     'Перегрев трансформатора ТМ-400/10',
     'Сработала газовая защита, температура масла выше нормы на 18 °C.',
     'Перегрев обмотки трансформатора',
     DATE '2026-07-12', DATE '2026-07-15',
     TIMESTAMPTZ '2026-07-12 11:00+03', TIMESTAMPTZ '2026-07-14 16:00+03',
     'Масло заменено, проверка изоляции 420 МОм, трансформатор введён в работу.',
     TIMESTAMPTZ '2026-07-12 10:30+03'),

    ('Z-2026-0007', 'Плановая',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-013'),
     (SELECT id FROM maintenance_types WHERE code = 'TO-2'),
     (SELECT id FROM crews WHERE code = 'BR-03'),
     (SELECT id FROM users WHERE email = 'belov@pmz.ru'),
     'Средний', 'Выполнена',
     'TO-2 электродвигателя 4А250М4У3',
     'Квартальное ТО: замер сопротивления изоляции, проверка подшипников.',
     NULL,
     DATE '2026-03-25', DATE '2026-03-26',
     TIMESTAMPTZ '2026-03-25 09:00+03', TIMESTAMPTZ '2026-03-25 12:00+03',
     'Сопротивление изоляции 380 МОм, подшипники в норме.',
     TIMESTAMPTZ '2026-03-20 08:45+03'),

    -- Открытая заявка: попадает в «открыто на конец периода» и в простой
    ('Z-2026-0008', 'Текущая',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-009'),
     (SELECT id FROM maintenance_types WHERE code = 'TP'),
     (SELECT id FROM crews WHERE code = 'BR-02'),
     (SELECT id FROM users WHERE email = 'petrov@pmz.ru'),
     'Высокий', 'В работе',
     'Ожидание поставки термопары ТХК',
     'Установка ТВЧ-закалки простаивает, термопара вышла из строя, поставка ожидается со склада.',
     'Отказ термопары',
     DATE '2026-09-02', DATE '2026-09-05',
     TIMESTAMPTZ '2026-09-02 08:00+03', NULL,
     NULL,
     TIMESTAMPTZ '2026-09-01 15:00+03'),

    -- ---- 2027 год: плановые заявки из графика ТО
    ('Z-2027-0001', 'Плановая',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
     (SELECT id FROM maintenance_types WHERE code = 'TO-2'),
     (SELECT id FROM crews WHERE code = 'BR-01'),
     (SELECT id FROM users WHERE email = 'belov@pmz.ru'),
     'Средний', 'Создана',
     'TO-2 токарно-винторезного станка 16К20',
     'Квартальное ТО по графику на 2027 год.',
     NULL,
     DATE '2027-01-20', DATE '2027-01-21',
     NULL, NULL, NULL,
     TIMESTAMPTZ '2026-11-01 09:00+03'),

    ('Z-2027-0002', 'Плановая',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-002'),
     (SELECT id FROM maintenance_types WHERE code = 'TO-1'),
     (SELECT id FROM crews WHERE code = 'BR-01'),
     (SELECT id FROM users WHERE email = 'belov@pmz.ru'),
     'Средний', 'Создана',
     'TO-1 вертикально-фрезерного станка 6Р13Ф3',
     'Ежемесячное ТО по графику на 2027 год.',
     NULL,
     DATE '2027-01-25', DATE '2027-01-26',
     NULL, NULL, NULL,
     TIMESTAMPTZ '2026-11-01 09:05+03'),

    ('Z-2027-0003', 'Плановая',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-006'),
     (SELECT id FROM maintenance_types WHERE code = 'TO-1'),
     (SELECT id FROM crews WHERE code = 'BR-02'),
     (SELECT id FROM users WHERE email = 'zaytsev@pmz.ru'),
     'Средний', 'Назначена',
     'TO-1 сварочного автомата АДФ-1000',
     'Ежемесячное ТО по графику на 2027 год.',
     NULL,
     DATE '2027-02-05', DATE '2027-02-06',
     NULL, NULL, NULL,
     TIMESTAMPTZ '2026-11-01 09:10+03'),

    ('Z-2027-0004', 'Плановая',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-011'),
     (SELECT id FROM maintenance_types WHERE code = 'TO-1'),
     (SELECT id FROM crews WHERE code = 'BR-03'),
     (SELECT id FROM users WHERE email = 'belov@pmz.ru'),
     'Средний', 'Создана',
     'TO-1 трансформатора ТМ-400/10',
     'Ежемесячное ТО по графику на 2027 год.',
     NULL,
     DATE '2027-03-20', DATE '2027-03-21',
     NULL, NULL, NULL,
     TIMESTAMPTZ '2026-11-01 09:15+03'),

    ('Z-2027-0005', 'Плановая',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-013'),
     (SELECT id FROM maintenance_types WHERE code = 'TO-2'),
     (SELECT id FROM crews WHERE code = 'BR-03'),
     (SELECT id FROM users WHERE email = 'belov@pmz.ru'),
     'Средний', 'Создана',
     'TO-2 электродвигателя 4А250М4У3',
     'Квартальное ТО по графику на 2027 год.',
     NULL,
     DATE '2027-03-25', DATE '2027-03-26',
     NULL, NULL, NULL,
     TIMESTAMPTZ '2026-11-01 09:20+03'),

    ('Z-2027-0006', 'Плановая',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
     (SELECT id FROM maintenance_types WHERE code = 'TO-1'),
     (SELECT id FROM crews WHERE code = 'BR-01'),
     (SELECT id FROM users WHERE email = 'belov@pmz.ru'),
     'Средний', 'Создана',
     'TO-1 токарно-винторезного станка 16К20',
     'Ежемесячное ТО по графику на 2027 год.',
     NULL,
     DATE '2027-03-10', DATE '2027-03-11',
     NULL, NULL, NULL,
     TIMESTAMPTZ '2026-11-01 09:25+03');

-- =============================================================================
-- 9. Списание материалов по закрытым заявкам
--
--  unit_price копируется на момент списания — цена в справочнике потом
--  может измениться, а отчёт за прошлый период меняться не должен.
-- =============================================================================

INSERT INTO work_order_materials (work_order_id, material_id, quantity, unit_price, created_at)
SELECT wo.id, m.id, 2, m.price, wo.actual_end
  FROM work_orders wo, materials m
 WHERE wo.number = 'Z-2026-0001' AND m.sku = 'М-004';

INSERT INTO work_order_materials (work_order_id, material_id, quantity, unit_price, created_at)
SELECT wo.id, m.id, 4, m.price, wo.actual_end
  FROM work_orders wo, materials m
 WHERE wo.number = 'Z-2026-0001' AND m.sku = 'М-005';

INSERT INTO work_order_materials (work_order_id, material_id, quantity, unit_price, created_at)
SELECT wo.id, m.id, 1, m.price, wo.actual_end
  FROM work_orders wo, materials m
 WHERE wo.number = 'Z-2026-0002' AND m.sku = 'М-003';

INSERT INTO work_order_materials (work_order_id, material_id, quantity, unit_price, created_at)
SELECT wo.id, m.id, 2, m.price, wo.actual_end
  FROM work_orders wo, materials m
 WHERE wo.number = 'Z-2026-0003' AND m.sku = 'М-005';

INSERT INTO work_order_materials (work_order_id, material_id, quantity, unit_price, created_at)
SELECT wo.id, m.id, 5, m.price, wo.actual_end
  FROM work_orders wo, materials m
 WHERE wo.number = 'Z-2026-0004' AND m.sku = 'М-006';

INSERT INTO work_order_materials (work_order_id, material_id, quantity, unit_price, created_at)
SELECT wo.id, m.id, 2, m.price, wo.actual_end
  FROM work_orders wo, materials m
 WHERE wo.number = 'Z-2026-0005' AND m.sku = 'М-008';

INSERT INTO work_order_materials (work_order_id, material_id, quantity, unit_price, created_at)
SELECT wo.id, m.id, 20, m.price, wo.actual_end
  FROM work_orders wo, materials m
 WHERE wo.number = 'Z-2026-0006' AND m.sku = 'М-009';

INSERT INTO work_order_materials (work_order_id, material_id, quantity, unit_price, created_at)
SELECT wo.id, m.id, 3, m.price, wo.actual_end
  FROM work_orders wo, materials m
 WHERE wo.number = 'Z-2026-0006' AND m.sku = 'М-010';

-- =============================================================================
-- 10. График плановых ТО на 2027 год (Приложение 6, раздел 6.1 — 18 записей)
-- =============================================================================

INSERT INTO maintenance_schedule (equipment_id, maintenance_type_id, planned_date,
                                  status, crew_id, notes)
SELECT e.id, mt.id, d.planned_date, d.status, c.id, d.notes
  FROM (VALUES
        ('EQ-001', 'TO-2', DATE '2027-01-20', 'Назначено',   'BR-01', 'Январь, квартальное ТО'),
        ('EQ-002', 'TO-1', DATE '2027-01-25', 'Назначено',   'BR-01', 'Январь, ежемесячное ТО'),
        ('EQ-006', 'TO-1', DATE '2027-02-05', 'Назначено',   'BR-02', 'Февраль, ежемесячное ТО'),
        ('EQ-008', 'TO-2', DATE '2027-02-15', 'Запланировано','BR-02', 'Февраль, квартальное ТО'),
        ('EQ-001', 'TO-1', DATE '2027-03-10', 'Запланировано','BR-01', 'Март, ежемесячное ТО'),
        ('EQ-011', 'TO-1', DATE '2027-03-20', 'Запланировано','BR-03', 'Март, ежемесячное ТО'),
        ('EQ-013', 'TO-2', DATE '2027-03-25', 'Запланировано','BR-03', 'Март, квартальное ТО'),
        ('EQ-003', 'TO-2', DATE '2027-04-05', 'Запланировано','BR-01', 'Апрель, квартальное ТО'),
        ('EQ-010', 'TO-1', DATE '2027-04-15', 'Запланировано','BR-02', 'Апрель, ежемесячное ТО'),
        ('EQ-001', 'TO-3', DATE '2027-05-10', 'Запланировано','BR-01', 'Май, полугодовое ТО'),
        ('EQ-008', 'TO-1', DATE '2027-05-20', 'Запланировано','BR-02', 'Май, ежемесячное ТО'),
        ('EQ-011', 'TO-2', DATE '2027-06-05', 'Запланировано','BR-03', 'Июнь, квартальное ТО'),
        ('EQ-002', 'TO-2', DATE '2027-07-10', 'Запланировано','BR-01', 'Июль, квартальное ТО'),
        ('EQ-006', 'TO-2', DATE '2027-08-15', 'Запланировано','BR-02', 'Август, квартальное ТО'),
        ('EQ-001', 'TO-1', DATE '2027-09-10', 'Запланировано','BR-01', 'Сентябрь, ежемесячное ТО'),
        ('EQ-008', 'TO-3', DATE '2027-10-05', 'Запланировано','BR-02', 'Октябрь, полугодовое ТО'),
        ('EQ-011', 'TO-3', DATE '2027-11-10', 'Запланировано','BR-03', 'Ноябрь, полугодовое ТО'),
        ('EQ-001', 'TO-4', DATE '2027-12-15', 'Запланировано','BR-01', 'Декабрь, годовое ТО')
       ) AS d(inv, code, planned_date, status, crew_code, notes)
  JOIN equipment e          ON e.inventory_number = d.inv
  JOIN maintenance_types mt ON mt.code = d.code
  JOIN crews c              ON c.code = d.crew_code;

-- =============================================================================
-- 11. Выполненные ТО 2026 года
--
--  Нужны, чтобы функция get_next_maintenance_date считала от последнего
--  фактического ТО, а не всегда от даты ввода в эксплуатацию.
-- =============================================================================

INSERT INTO maintenance_schedule (equipment_id, maintenance_type_id, planned_date,
                                  status, crew_id, completed_date, notes)
SELECT e.id, mt.id, d.planned_date, 'Выполнено', c.id, d.completed_date, d.notes
  FROM (VALUES
        ('EQ-001', 'TO-1', DATE '2026-09-10', DATE '2026-09-10', 'BR-01', 'Сентябрь 2026, выполнено в срок'),
        ('EQ-002', 'TO-2', DATE '2026-07-10', DATE '2026-07-10', 'BR-01', 'Июль 2026, выполнено в срок'),
        ('EQ-008', 'TO-1', DATE '2026-05-20', DATE '2026-05-21', 'BR-02', 'Май 2026, выполнено с задержкой на день'),
        ('EQ-011', 'TO-1', DATE '2026-08-20', DATE '2026-08-20', 'BR-03', 'Август 2026, выполнено в срок')
       ) AS d(inv, code, planned_date, completed_date, crew_code, notes)
  JOIN equipment e          ON e.inventory_number = d.inv
  JOIN maintenance_types mt ON mt.code = d.code
  JOIN crews c              ON c.code = d.crew_code;

-- =============================================================================
-- 12. Синхронизация счётчиков номеров заявок
--
--  Номера в seed заданы явно, поэтому счётчик нужно «догнать»: иначе первая
--  заявка из приложения получит Z-2026-0001 и упадёт на UNIQUE.
-- =============================================================================

INSERT INTO work_order_counters (year, last_value)
SELECT substring(number from 3 for 4)::smallint,
       max(substring(number from 8 for 4)::integer)
  FROM work_orders
 GROUP BY substring(number from 3 for 4)
ON CONFLICT (year) DO UPDATE SET last_value = EXCLUDED.last_value;

-- =============================================================================
-- 13. Сверка остатков склада с Приложением 6
--
--  Триггер trg_wom_stock_apply уменьшил остатки на объём исторических
--  списаний. Итог обязан совпасть с текущими остатками Приложения 6 —
--  иначе либо в разделе 7, либо в разделе 9 ошибка, и это нужно узнать
--  сейчас, а не на защите.
-- =============================================================================

DO $$
DECLARE
    v_bad text;
BEGIN
    SELECT string_agg(format('%s: %s вместо %s', m.sku, m.stock, e.stock), '; ')
      INTO v_bad
      FROM materials m
      JOIN (VALUES ('М-001', 200::numeric), ('М-002',  80::numeric),
                   ('М-003',  15::numeric), ('М-004',  10::numeric),
                   ('М-005',  50::numeric), ('М-006', 300::numeric),
                   ('М-007', 500::numeric), ('М-008',  20::numeric),
                   ('М-009', 150::numeric), ('М-010',  30::numeric))
           AS e(sku, stock) ON e.sku = m.sku
     WHERE m.stock <> e.stock;

    IF v_bad IS NOT NULL THEN
        RAISE EXCEPTION 'Остатки не совпали с Приложением 6: %', v_bad;
    END IF;

    RAISE NOTICE 'PASS | остатки 10 материалов после списаний совпадают с Приложением 6';
END $$;

COMMIT;

-- =============================================================================
--  Контрольные суммы после наполнения:
--      SELECT 'equipment', count(*) FROM equipment
--      UNION ALL SELECT 'users', count(*) FROM users
--      UNION ALL SELECT 'work_orders', count(*) FROM work_orders
--      UNION ALL SELECT 'maintenance_schedule', count(*) FROM maintenance_schedule
--      UNION ALL SELECT 'materials', count(*) FROM materials;
--
--  Ожидается: equipment 16, users 16, work_orders 14,
--             maintenance_schedule 22, materials 10.
-- =============================================================================
