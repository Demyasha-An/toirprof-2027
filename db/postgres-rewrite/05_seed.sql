-- =============================================================================
--  ТОиР-Проф 2027 · База данных · Файл 5/6 — тестовые данные
--
--  Данные осмысленные и согласованы между собой: цеха, бригады, оборудование,
--  заявки, списания и график ТО описывают одну картину.
--
--  Даты заявок лежат в прошлом (2026 год), потому что триггер №2 запрещает
--  дату создания позже текущей. Плановые даты графика ТО — 2027 год.
--
--  Пароли: у всех демо-пользователей пароль toirprof. В password_hash лежит
--  хеш PBKDF2-HMAC-SHA256 в формате pbkdf2_sha256$итерации$соль$хеш —
--  его понимает api/app/security.py.
-- =============================================================================

BEGIN;

-- =============================================================================
-- 1. Роли
-- =============================================================================
INSERT INTO roles (code, name, description) VALUES
    ('admin',       'Администратор',  'Полный доступ ко всем данным и настройкам'),
    ('manager',     'Руководитель',   'Чтение всех данных, отчёты и аналитика'),
    ('engineer',    'Инженер',        'Справочники, заявки, график ТО, аналитика'),
    ('master',      'Мастер цеха',    'Данные только своего цеха'),
    ('crew_member', 'Член бригады',   'Свои заявки и списание материалов');

-- =============================================================================
-- 2. Цеха
-- =============================================================================
INSERT INTO workshops (code, name, location) VALUES
    ('МСЦ', 'Механосборочный цех', 'Корпус 1, блок А'),
    ('ЛЦ',  'Литейный цех',        'Корпус 2'),
    ('КЦ',  'Кузнечный цех',       'Корпус 3'),
    ('ПЦ',  'Прессовый цех',       'Корпус 4');

-- =============================================================================
-- 3. Пользователи
-- =============================================================================
INSERT INTO users (email, password_hash, full_name, phone, role_id, workshop_id, position, birth_date)
VALUES
    ('admin@pmz.ru',
     'pbkdf2_sha256$200000$305881637233e948e6429c47a60adc69$da6aeb20fd25487144000cd5db7d5ac25e2d64f365cfca920ed82b98002b557f',
     'Соколов Илья Андреевич', '+7 (351) 100-00-01',
     (SELECT id FROM roles WHERE code = 'admin'), NULL,
     'Администратор системы', DATE '1985-04-12'),

    ('gromov@pmz.ru',
     'pbkdf2_sha256$200000$1f3688f93b271c9a6f5d78fc81f8e4d1$0d905ff70ff90798c9b19957612f666440c06371a6feac0b76af98c330bffd1b',
     'Громов Павел Сергеевич', '+7 (351) 100-00-02',
     (SELECT id FROM roles WHERE code = 'manager'), NULL,
     'Начальник отдела ТОиР', DATE '1979-09-23'),

    ('belov@pmz.ru',
     'pbkdf2_sha256$200000$1b61cc1db26f4f0da628a79cbc3654d6$00da35df214ab5bf3159d9de3329dde4463f4e6b14d92681cb2e56bca3fed01d',
     'Белов Артём Викторович', '+7 (351) 100-00-03',
     (SELECT id FROM roles WHERE code = 'engineer'), NULL,
     'Ведущий инженер', DATE '1988-02-17'),

    ('ivanov@pmz.ru',
     'pbkdf2_sha256$200000$4b9574ccc259cfd469328c199888104e$935190749496e040bcc84b42f75c57cbc6184a4dba74cbf17ec5eb08edecea4a',
     'Иванов Денис Олегович', '+7 (351) 100-00-04',
     (SELECT id FROM roles WHERE code = 'master'),
     (SELECT id FROM workshops WHERE code = 'МСЦ'),
     'Мастер механосборочного цеха', DATE '1983-06-30'),

    ('petrov@pmz.ru',
     'pbkdf2_sha256$200000$21644d7873c398232b937ff9fc873b41$797b5f4732b14e7efce386c046e95a115535a9e7e495ad224a55b429d7d14bc5',
     'Петров Максим Игоревич', '+7 (351) 100-00-05',
     (SELECT id FROM roles WHERE code = 'master'),
     (SELECT id FROM workshops WHERE code = 'ЛЦ'),
     'Мастер литейного цеха', DATE '1986-11-05'),

    ('volkov@pmz.ru',
     'pbkdf2_sha256$200000$d9549327dd9ddbcb7ebfdd1d139c435a$29358efbf47b19bc8e05232c95379199dc51f75d457abf8ef61c980d08fc8fb9',
     'Волков Роман Алексеевич', '+7 (351) 100-00-06',
     (SELECT id FROM roles WHERE code = 'master'),
     (SELECT id FROM workshops WHERE code = 'КЦ'),
     'Мастер кузнечного цеха', DATE '1981-03-08'),

    ('orlov@pmz.ru',
     'pbkdf2_sha256$200000$7be0d5d3da19c24a13a4749780f88587$c4cf80576461720ba10511ed4707f3b5aa529c0b384c91dd4e5314d7128bd5d9',
     'Орлов Сергей Николаевич', '+7 (351) 100-00-07',
     (SELECT id FROM roles WHERE code = 'master'),
     (SELECT id FROM workshops WHERE code = 'ПЦ'),
     'Мастер прессового цеха', DATE '1984-07-19'),

    ('kuznetsov@pmz.ru',
     'pbkdf2_sha256$200000$8777e5026414b18bc457dc1541071ef4$55048927cdeb3f78726130116d5caa85c74b0563aa772cdd26bf1a131a0fb2e1',
     'Кузнецов Андрей Петрович', '+7 (351) 100-00-08',
     (SELECT id FROM roles WHERE code = 'crew_member'),
     (SELECT id FROM workshops WHERE code = 'МСЦ'),
     'Слесарь-ремонтник 5 разряда', DATE '1990-01-25'),

    ('sidorov@pmz.ru',
     'pbkdf2_sha256$200000$e50748c88eadec842cd3a1abe6930054$5eda5bd5225c4829ffd9422c6e46676e71ed03eb7c1c724061474838e2f63e71',
     'Сидоров Кирилл Евгеньевич', '+7 (351) 100-00-09',
     (SELECT id FROM roles WHERE code = 'crew_member'),
     (SELECT id FROM workshops WHERE code = 'МСЦ'),
     'Слесарь-ремонтник 4 разряда', DATE '1992-05-14'),

    ('morozov@pmz.ru',
     'pbkdf2_sha256$200000$fd0883ce04b50879ac9835e576599d26$19ff5faecab8dd6030136426721b6afe7e0a75921261b0a16452e4f53ac9c710',
     'Морозов Дмитрий Вадимович', '+7 (351) 100-00-10',
     (SELECT id FROM roles WHERE code = 'crew_member'),
     (SELECT id FROM workshops WHERE code = 'ЛЦ'),
     'Слесарь-ремонтник 5 разряда', DATE '1989-08-03'),

    ('popov@pmz.ru',
     'pbkdf2_sha256$200000$a3a80477e8a0482d151d54097b6cb02c$06c99d0336e3c0373172502da45e0108a104cab8f232e47f18eb66247e4e553d',
     'Попов Егор Александрович', '+7 (351) 100-00-11',
     (SELECT id FROM roles WHERE code = 'crew_member'),
     (SELECT id FROM workshops WHERE code = 'ЛЦ'),
     'Слесарь-ремонтник 3 разряда', DATE '1995-12-01'),

    ('kozlov@pmz.ru',
     'pbkdf2_sha256$200000$f91629bd3a4eca1b5e4f4691eb4dbc66$9fd4f664e686289dae7beb22745e0cf25ada9044b89d1425625bbec71380bb9f',
     'Козлов Никита Фёдорович', '+7 (351) 100-00-12',
     (SELECT id FROM roles WHERE code = 'crew_member'),
     (SELECT id FROM workshops WHERE code = 'КЦ'),
     'Слесарь-ремонтник 4 разряда', DATE '1991-04-21'),

    ('novikov@pmz.ru',
     'pbkdf2_sha256$200000$f404f853283559fc715909ff649099c3$1b15c595e28b505c2fa6eadd7788886e179b3066a6642e88752bcfd164c43e23',
     'Новиков Тимур Русланович', '+7 (351) 100-00-13',
     (SELECT id FROM roles WHERE code = 'crew_member'),
     (SELECT id FROM workshops WHERE code = 'ПЦ'),
     'Слесарь-ремонтник 4 разряда', DATE '1993-10-09');

-- =============================================================================
-- 4. Бригады и их состав
-- =============================================================================
INSERT INTO crews (code, name, workshop_id, leader_user_id)
VALUES
    ('BR-01', 'Бригада №1 (механосборочный цех)',
     (SELECT id FROM workshops WHERE code = 'МСЦ'),
     (SELECT id FROM users WHERE email = 'ivanov@pmz.ru')),

    ('BR-02', 'Бригада №2 (литейный цех)',
     (SELECT id FROM workshops WHERE code = 'ЛЦ'),
     (SELECT id FROM users WHERE email = 'petrov@pmz.ru')),

    ('BR-03', 'Бригада №3 (кузнечный цех)',
     (SELECT id FROM workshops WHERE code = 'КЦ'),
     (SELECT id FROM users WHERE email = 'volkov@pmz.ru')),

    ('BR-04', 'Бригада №4 (прессовый цех)',
     (SELECT id FROM workshops WHERE code = 'ПЦ'),
     (SELECT id FROM users WHERE email = 'orlov@pmz.ru'));

INSERT INTO crew_members (crew_id, user_id, joined_date)
VALUES
    ((SELECT id FROM crews WHERE code = 'BR-01'), (SELECT id FROM users WHERE email = 'kuznetsov@pmz.ru'), DATE '2024-02-01'),
    ((SELECT id FROM crews WHERE code = 'BR-01'), (SELECT id FROM users WHERE email = 'sidorov@pmz.ru'),   DATE '2024-06-10'),
    ((SELECT id FROM crews WHERE code = 'BR-02'), (SELECT id FROM users WHERE email = 'morozov@pmz.ru'),   DATE '2023-09-15'),
    ((SELECT id FROM crews WHERE code = 'BR-02'), (SELECT id FROM users WHERE email = 'popov@pmz.ru'),     DATE '2025-01-20'),
    ((SELECT id FROM crews WHERE code = 'BR-03'), (SELECT id FROM users WHERE email = 'kozlov@pmz.ru'),    DATE '2024-03-04'),
    ((SELECT id FROM crews WHERE code = 'BR-04'), (SELECT id FROM users WHERE email = 'novikov@pmz.ru'),   DATE '2024-08-12');

-- =============================================================================
-- 5. Оборудование
-- =============================================================================
INSERT INTO equipment
    (inventory_number, name, model, manufacturer, workshop_id, location,
     status, commissioned_date, decommissioned_date, notes)
VALUES
    ('EQ-001', 'Токарно-фрезерный центр', 'TF-500', 'ООО «СтанкоМаш»',
     (SELECT id FROM workshops WHERE code = 'МСЦ'), 'Участок 1, позиция 3',
     'в работе', DATE '2019-04-15', NULL, 'Высокая загрузка, ТО по графику'),

    ('EQ-002', 'Фрезерный станок с ЧПУ', 'FNC-320', 'ООО «СтанкоМаш»',
     (SELECT id FROM workshops WHERE code = 'МСЦ'), 'Участок 1, позиция 7',
     'в работе', DATE '2020-09-01', NULL, NULL),

    ('EQ-003', 'Литьевая машина', 'LM-250', 'АО «УралЛитьё»',
     (SELECT id FROM workshops WHERE code = 'ЛЦ'), 'Формовочный участок',
     'в работе', DATE '2018-11-20', NULL, 'Повышенный износ гидравлики'),

    ('EQ-004', 'Плавильная печь', 'PP-800', 'АО «УралЛитьё»',
     (SELECT id FROM workshops WHERE code = 'ЛЦ'), 'Плавильный участок',
     'в ремонте', DATE '2017-05-10', NULL, 'Замена футеровки'),

    ('EQ-005', 'Шлифовальный станок', 'SH-150', 'ООО «ТехноПром»',
     (SELECT id FROM workshops WHERE code = 'МСЦ'), 'Участок 2, позиция 2',
     'в работе', DATE '2021-02-18', NULL, NULL),

    ('EQ-006', 'Ковочный пресс', 'KP-1000', 'ООО «ТехноПром»',
     (SELECT id FROM workshops WHERE code = 'КЦ'), 'Ковочный участок',
     'в простое', DATE '2016-07-01', NULL, 'Ожидание запчастей'),

    ('EQ-007', 'Гидравлический пресс', 'GP-400', 'ООО «ТехноПром»',
     (SELECT id FROM workshops WHERE code = 'ПЦ'), 'Прессовый участок',
     'в работе', DATE '2020-03-25', NULL, NULL),

    ('EQ-008', 'Сверлильный станок', 'SV-80', 'ООО «СтанкоМаш»',
     (SELECT id FROM workshops WHERE code = 'МСЦ'), 'Участок 3, позиция 1',
     'в работе', DATE '2022-06-30', NULL, NULL),

    ('EQ-009', 'Ленточная пила', 'LP-200', 'ООО «ТехноПром»',
     (SELECT id FROM workshops WHERE code = 'ЛЦ'), 'Заготовительный участок',
     'в работе', DATE '2021-10-12', NULL, NULL),

    ('EQ-010', 'Токарный станок', 'TS-120', 'ООО «СтанкоМаш»',
     (SELECT id FROM workshops WHERE code = 'КЦ'), 'Участок 2, позиция 4',
     'выведено из эксплуатации', DATE '2012-03-01', DATE '2025-11-30',
     'Списан по износу, возврат в эксплуатацию запрещён');

-- =============================================================================
-- 6. Виды ТО
-- =============================================================================
INSERT INTO maintenance_types (code, name, interval_days, description) VALUES
    ('TO-1', 'Ежемесячное ТО',      30,  'Осмотр, смазка, проверка креплений'),
    ('TO-2', 'Квартальное ТО',      90,  'Замена фильтров, регулировка узлов'),
    ('TO-3', 'Годовое ТО',          365, 'Полная ревизия и замена изношенных деталей');

-- =============================================================================
-- 7. Материалы
--     Остатки заданы с запасом: списание по заявкам не уводит их в минус.
-- =============================================================================
INSERT INTO materials (sku, name, unit, unit_price, stock_quantity, min_quantity) VALUES
    ('М-001', 'Подшипник шпинделя',   'шт.', 1850.00,  40.000, 5.000),
    ('М-002', 'Сальник гидравлический', 'шт.', 640.00, 25.000, 4.000),
    ('М-003', 'Масло индустриальное', 'л',    320.00,  60.000, 10.000),
    ('М-004', 'Фильтр масляный',      'шт.',  780.00,  18.000, 3.000),
    ('М-005', 'Ремень приводной',      'шт.', 2150.00,  12.000, 2.000),
    ('М-006', 'Болт М12',             'шт.',   45.00, 500.000, 50.000),
    ('М-007', 'Шайба пружинная',      'шт.',    8.00, 300.000, 30.000),
    ('М-008', 'Футеровка печи',       'компл.', 42000.00, 4.000, 1.000),
    ('М-009', 'Кабель силовой',       'м',     240.00,  45.000, 10.000),
    ('М-010', 'Датчик температуры',   'шт.', 1250.00,  20.000, 3.000);

-- =============================================================================
-- 8. Заявки на ремонт
--     Правила: created_date ≤ плановое начало < плановое окончание,
--     фактическое начало не раньше создания, фактическое окончание позже
--     фактического начала, у выполненной заявки есть фактическое окончание.
-- =============================================================================
INSERT INTO work_orders
    (number, equipment_id, created_by_user_id, crew_id, status, priority, title, description,
     created_date, planned_start_date, planned_end_date, actual_start_date, actual_end_date,
     completion_report)
VALUES
    ('Z-2026-0001',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
     (SELECT id FROM users WHERE email = 'ivanov@pmz.ru'),
     (SELECT id FROM crews WHERE code = 'BR-01'),
     'выполнена', 'высокий', 'Замена подшипника шпинделя',
     'Посторонний шум при вращении шпинделя на высоких оборотах',
     DATE '2026-09-01', DATE '2026-09-02', DATE '2026-09-05',
     DATE '2026-09-02', DATE '2026-09-04',
     'Подшипник заменён, биение в норме, станок запущен в работу'),

    ('Z-2026-0002',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-002'),
     (SELECT id FROM users WHERE email = 'ivanov@pmz.ru'),
     (SELECT id FROM crews WHERE code = 'BR-01'),
     'выполнена', 'средний', 'Замена сальника и долив масла',
     'Подтекание масла из редуктора',
     DATE '2026-09-10', DATE '2026-09-11', DATE '2026-09-13',
     DATE '2026-09-11', DATE '2026-09-12',
     'Сальник заменён, масло долито, течь устранена'),

    ('Z-2026-0003',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-003'),
     (SELECT id FROM users WHERE email = 'petrov@pmz.ru'),
     (SELECT id FROM crews WHERE code = 'BR-02'),
     'выполнена', 'средний', 'Замена масляных фильтров',
     'Плановое обслуживание гидравлической системы',
     DATE '2026-10-01', DATE '2026-10-02', DATE '2026-10-04',
     DATE '2026-10-02', DATE '2026-10-03',
     'Фильтры заменены, давление в норме'),

    ('Z-2026-0004',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-004'),
     (SELECT id FROM users WHERE email = 'petrov@pmz.ru'),
     (SELECT id FROM crews WHERE code = 'BR-02'),
     'в работе', 'аварийный', 'Замена футеровки печи',
     'Трещины футеровки, требуется срочная замена',
     DATE '2026-11-20', DATE '2026-11-21', DATE '2026-11-25',
     DATE '2026-11-21', NULL, NULL),

    ('Z-2026-0005',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-005'),
     (SELECT id FROM users WHERE email = 'ivanov@pmz.ru'),
     (SELECT id FROM crews WHERE code = 'BR-01'),
     'в работе', 'средний', 'Регулировка привода шлифовального круга',
     'Вибрация при работе на высоких подачах',
     DATE '2026-12-01', DATE '2026-12-02', DATE '2026-12-06',
     DATE '2026-12-02', NULL, NULL),

    ('Z-2026-0006',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-006'),
     (SELECT id FROM users WHERE email = 'volkov@pmz.ru'),
     (SELECT id FROM crews WHERE code = 'BR-03'),
     'назначена', 'высокий', 'Ремонт гидростанции пресса',
     'Падение давления в гидросистеме',
     DATE '2026-11-25', DATE '2026-11-26', DATE '2026-11-30',
     NULL, NULL, NULL),

    ('Z-2026-0007',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-007'),
     (SELECT id FROM users WHERE email = 'orlov@pmz.ru'),
     (SELECT id FROM crews WHERE code = 'BR-04'),
     'назначена', 'низкий', 'Плановая ревизия гидроцилиндров',
     'Осмотр по графику ТО',
     DATE '2026-12-05', DATE '2026-12-15', DATE '2026-12-20',
     NULL, NULL, NULL),

    ('Z-2026-0008',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-008'),
     (SELECT id FROM users WHERE email = 'belov@pmz.ru'),
     (SELECT id FROM crews WHERE code = 'BR-01'),
     'создана', 'низкий', 'Замена патрона сверлильного станка',
     'Люфт патрона, требуется замена',
     DATE '2026-12-08', DATE '2026-12-18', DATE '2026-12-22',
     NULL, NULL, NULL),

    ('Z-2026-0009',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-009'),
     (SELECT id FROM users WHERE email = 'petrov@pmz.ru'),
     (SELECT id FROM crews WHERE code = 'BR-02'),
     'отменена', 'низкий', 'Замена пильного полотна',
     'Заявка отменена: полотно заменили в рамках ТО',
     DATE '2026-10-15', DATE '2026-10-16', DATE '2026-10-18',
     NULL, NULL, NULL),

    ('Z-2026-0010',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
     (SELECT id FROM users WHERE email = 'ivanov@pmz.ru'),
     (SELECT id FROM crews WHERE code = 'BR-01'),
     'выполнена', 'средний', 'Замена приводного ремня',
     'Износ ремня привода',
     DATE '2026-10-20', DATE '2026-10-21', DATE '2026-10-23',
     DATE '2026-10-21', DATE '2026-10-22',
     'Ремень заменён, натяжение проверено'),

    ('Z-2026-0011',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-002'),
     (SELECT id FROM users WHERE email = 'belov@pmz.ru'),
     (SELECT id FROM crews WHERE code = 'BR-01'),
     'назначена', 'высокий', 'Замена датчика температуры',
     'Ложные срабатывания датчика',
     DATE '2026-11-10', DATE '2026-11-12', DATE '2026-11-15',
     NULL, NULL, NULL),

    ('Z-2026-0012',
     (SELECT id FROM equipment WHERE inventory_number = 'EQ-003'),
     (SELECT id FROM users WHERE email = 'petrov@pmz.ru'),
     (SELECT id FROM crews WHERE code = 'BR-02'),
     'в работе', 'средний', 'Ремонт узла впрыска',
     'Нестабильная подача материала',
     DATE '2026-12-03', DATE '2026-12-04', DATE '2026-12-10',
     DATE '2026-12-04', NULL, NULL);

-- =============================================================================
-- 9. Списание материалов по заявкам
-- =============================================================================
INSERT INTO work_order_materials (work_order_id, material_id, quantity, unit_price)
VALUES
    ((SELECT id FROM work_orders WHERE number = 'Z-2026-0001'),
     (SELECT id FROM materials WHERE sku = 'М-001'), 2.000, 1850.00),

    ((SELECT id FROM work_orders WHERE number = 'Z-2026-0001'),
     (SELECT id FROM materials WHERE sku = 'М-006'), 8.000, 45.00),

    ((SELECT id FROM work_orders WHERE number = 'Z-2026-0002'),
     (SELECT id FROM materials WHERE sku = 'М-002'), 1.000, 640.00),

    ((SELECT id FROM work_orders WHERE number = 'Z-2026-0002'),
     (SELECT id FROM materials WHERE sku = 'М-003'), 5.000, 320.00),

    ((SELECT id FROM work_orders WHERE number = 'Z-2026-0003'),
     (SELECT id FROM materials WHERE sku = 'М-004'), 2.000, 780.00),

    ((SELECT id FROM work_orders WHERE number = 'Z-2026-0010'),
     (SELECT id FROM materials WHERE sku = 'М-005'), 1.000, 2150.00),

    ((SELECT id FROM work_orders WHERE number = 'Z-2026-0004'),
     (SELECT id FROM materials WHERE sku = 'М-001'), 1.000, 1850.00);

-- =============================================================================
-- 10. График планового ТО: выполненные ТО 2026 года
--     Нужны, чтобы функция get_next_maintenance_date считала от последнего
--     фактического ТО, а не всегда от даты ввода в эксплуатацию.
-- =============================================================================
INSERT INTO maintenance_schedule
    (equipment_id, maintenance_type_id, planned_date, status, crew_id, completed_date, work_order_id, notes)
VALUES
    ((SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
     (SELECT id FROM maintenance_types WHERE code = 'TO-1'),
     DATE '2026-10-21', 'выполнено',
     (SELECT id FROM crews WHERE code = 'BR-01'), DATE '2026-10-22',
     (SELECT id FROM work_orders WHERE number = 'Z-2026-0010'),
     'Выполнено вместе с заменой ремня'),

    ((SELECT id FROM equipment WHERE inventory_number = 'EQ-001'),
     (SELECT id FROM maintenance_types WHERE code = 'TO-2'),
     DATE '2026-07-01', 'выполнено',
     (SELECT id FROM crews WHERE code = 'BR-01'), DATE '2026-07-02',
     NULL, 'Квартальное ТО без заявки'),

    ((SELECT id FROM equipment WHERE inventory_number = 'EQ-002'),
     (SELECT id FROM maintenance_types WHERE code = 'TO-1'),
     DATE '2026-09-11', 'выполнено',
     (SELECT id FROM crews WHERE code = 'BR-01'), DATE '2026-09-12',
     (SELECT id FROM work_orders WHERE number = 'Z-2026-0002'),
     'Совмещено с ремонтом редуктора'),

    ((SELECT id FROM equipment WHERE inventory_number = 'EQ-003'),
     (SELECT id FROM maintenance_types WHERE code = 'TO-1'),
     DATE '2026-10-02', 'выполнено',
     (SELECT id FROM crews WHERE code = 'BR-02'), DATE '2026-10-03',
     (SELECT id FROM work_orders WHERE number = 'Z-2026-0003'),
     'Совмещено с заменой фильтров'),

    ((SELECT id FROM equipment WHERE inventory_number = 'EQ-003'),
     (SELECT id FROM maintenance_types WHERE code = 'TO-3'),
     DATE '2026-05-15', 'выполнено',
     (SELECT id FROM crews WHERE code = 'BR-02'), DATE '2026-05-16',
     NULL, 'Годовая ревизия'),

    ((SELECT id FROM equipment WHERE inventory_number = 'EQ-004'),
     (SELECT id FROM maintenance_types WHERE code = 'TO-2'),
     DATE '2026-06-10', 'выполнено',
     (SELECT id FROM crews WHERE code = 'BR-02'), DATE '2026-06-11',
     NULL, 'Квартальное ТО'),

    ((SELECT id FROM equipment WHERE inventory_number = 'EQ-004'),
     (SELECT id FROM maintenance_types WHERE code = 'TO-1'),
     DATE '2026-11-01', 'просрочено',
     (SELECT id FROM crews WHERE code = 'BR-02'), NULL, NULL,
     'Не выполнено: оборудование в ремонте');

-- =============================================================================
-- 11. График планового ТО на 2027 год — 18 записей
-- =============================================================================
INSERT INTO maintenance_schedule (equipment_id, maintenance_type_id, planned_date, status, crew_id, notes)
SELECT e.id, mt.id, d.planned_date, d.status, c.id, d.notes
  FROM (VALUES
        ('EQ-001', 'TO-2', DATE '2027-01-20', 'назначено',    'BR-01', 'Январь, квартальное ТО'),
        ('EQ-002', 'TO-1', DATE '2027-01-25', 'назначено',    'BR-01', 'Январь, ежемесячное ТО'),
        ('EQ-006', 'TO-1', DATE '2027-02-05', 'назначено',    'BR-03', 'Февраль, ежемесячное ТО'),
        ('EQ-003', 'TO-1', DATE '2027-02-10', 'запланировано', 'BR-02', 'Февраль, ежемесячное ТО'),
        ('EQ-005', 'TO-2', DATE '2027-02-18', 'запланировано', 'BR-01', 'Февраль, квартальное ТО'),
        ('EQ-007', 'TO-1', DATE '2027-03-01', 'запланировано', 'BR-04', 'Март, ежемесячное ТО'),
        ('EQ-001', 'TO-1', DATE '2027-03-10', 'запланировано', 'BR-01', 'Март, ежемесячное ТО'),
        ('EQ-004', 'TO-2', DATE '2027-03-15', 'запланировано', 'BR-02', 'Март, квартальное ТО'),
        ('EQ-008', 'TO-1', DATE '2027-03-20', 'запланировано', 'BR-01', 'Март, ежемесячное ТО'),
        ('EQ-009', 'TO-3', DATE '2027-04-01', 'запланировано', 'BR-02', 'Апрель, годовое ТО'),
        ('EQ-002', 'TO-2', DATE '2027-04-20', 'запланировано', 'BR-01', 'Апрель, квартальное ТО'),
        ('EQ-005', 'TO-1', DATE '2027-05-05', 'запланировано', 'BR-01', 'Май, ежемесячное ТО'),
        ('EQ-003', 'TO-3', DATE '2027-06-01', 'запланировано', 'BR-02', 'Июнь, годовое ТО'),
        ('EQ-006', 'TO-2', DATE '2027-06-15', 'запланировано', 'BR-03', 'Июнь, квартальное ТО'),
        ('EQ-007', 'TO-3', DATE '2027-07-01', 'запланировано', 'BR-04', 'Июль, годовое ТО'),
        ('EQ-004', 'TO-1', DATE '2027-08-10', 'запланировано', 'BR-02', 'Август, ежемесячное ТО'),
        ('EQ-008', 'TO-2', DATE '2027-09-01', 'запланировано', 'BR-01', 'Сентябрь, квартальное ТО'),
        ('EQ-009', 'TO-1', DATE '2027-10-12', 'запланировано', 'BR-02', 'Октябрь, ежемесячное ТО')
       ) AS d (inventory_number, type_code, planned_date, status, crew_code, notes)
  JOIN equipment e         ON e.inventory_number = d.inventory_number
  JOIN maintenance_types mt ON mt.code = d.type_code
  LEFT JOIN crews c        ON c.code = d.crew_code;

-- =============================================================================
-- 12. Остатки материалов после списаний
--     Явно фиксируем остаток, чтобы seed давал одинаковый результат
--     независимо от того, применены ли триггеры из файла 04.
-- =============================================================================
UPDATE materials m
   SET stock_quantity = v.stock
  FROM (VALUES
        ('М-001', 37.000),
        ('М-002', 24.000),
        ('М-003', 55.000),
        ('М-004', 16.000),
        ('М-005', 11.000),
        ('М-006', 492.000),
        ('М-007', 300.000),
        ('М-008', 4.000),
        ('М-009', 45.000),
        ('М-010', 20.000)
       ) AS v (sku, stock)
 WHERE m.sku = v.sku;

COMMIT;
