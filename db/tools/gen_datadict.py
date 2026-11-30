"""Generate the ТОиР-Проф dictionary from the live PostgreSQL catalog (stdlib only)."""
import csv
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys

TABLES = dict(zip(
    'roles workshops users equipment equipment_status_history maintenance_types crews crew_members materials maintenance_schedule work_orders work_order_materials operation_log work_order_counters'.split(),
    ['Роли', 'Цеха', 'Пользователи', 'Оборудование', 'История статусов оборудования', 'Виды ТОиР', 'Ремонтные бригады', 'Состав бригад', 'Материалы и ЗИП', 'График планового ТО', 'Заявки на ремонт и ТО', 'Списание материалов', 'Журнал операций', 'Счётчики номеров заявок']))

# Explicit per-table coverage makes catalog drift visible, including technical fields.
FIELDS = {
    'roles': 'id code name description',
    'workshops': 'id code name',
    'users': 'id email phone last_name first_name middle_name password_hash role_id workshop_id birth_date is_active registered_at created_at updated_at',
    'equipment': 'id inventory_number name model serial_number manufacturer workshop_id commission_date start_date decommission_date status criticality warranty_until passport_url notes created_at updated_at created_by updated_by',
    'equipment_status_history': 'id equipment_id status changed_at changed_by reason',
    'maintenance_types': 'id code name description interval_days interval_hours planned_duration_hours requires_shutdown is_active',
    'crews': 'id code name specialty workshop_id is_active created_at',
    'crew_members': 'id crew_id user_id joined_at',
    'materials': 'id sku name unit stock min_stock location price supplier is_active created_at updated_at',
    'maintenance_schedule': 'id equipment_id maintenance_type_id planned_date status crew_id completed_date work_order_id notes created_at updated_at',
    'work_orders': 'id number order_type equipment_id maintenance_type_id schedule_id crew_id created_by assigned_to priority status title description failure_reason planned_start planned_end actual_start actual_end downtime_hours completion_report closed_at created_at updated_at',
    'work_order_materials': 'id work_order_id material_id quantity unit_price cost created_at',
    'operation_log': 'id user_id table_name record_id operation old_values new_values created_at',
    'work_order_counters': 'year last_value',
}
COMMON = {
    'id': 'Уникальный идентификатор записи.', 'code': 'Уникальный код справочной записи.',
    'name': 'Наименование записи.', 'description': 'Текстовое описание записи.',
    'created_at': 'Дата и время создания записи.', 'updated_at': 'Дата и время последнего обновления записи.',
    'created_by': 'Идентификатор пользователя, создавшего запись.', 'updated_by': 'Идентификатор пользователя, обновившего запись.',
    'is_active': 'Признак активности записи.', 'workshop_id': 'Идентификатор связанного цеха.',
    'equipment_id': 'Идентификатор обслуживаемого оборудования.', 'maintenance_type_id': 'Идентификатор вида ТОиР.',
    'crew_id': 'Идентификатор назначенной бригады.', 'user_id': 'Идентификатор связанного пользователя.',
    'work_order_id': 'Идентификатор связанной заявки на ремонт или ТО.', 'notes': 'Дополнительные примечания.',
}
SPECIFIC = {
    'users': dict(email='Уникальный адрес электронной почты; проверяется формат адреса.', phone='Уникальный телефон: необязательный знак + и от 10 до 15 цифр.', last_name='Фамилия пользователя.', first_name='Имя пользователя.', middle_name='Отчество пользователя.', password_hash='Хеш пароля пользователя; не открытый пароль.', role_id='Идентификатор роли пользователя.', birth_date='Дата рождения: не ранее 01.01.1940 и строго раньше текущей даты.', registered_at='Дата и время регистрации пользователя.'),
    'equipment': dict(inventory_number='Уникальный инвентарный номер оборудования.', model='Модель оборудования.', serial_number='Заводской серийный номер оборудования.', manufacturer='Наименование изготовителя оборудования.', commission_date='Дата ввода в эксплуатацию по акту; не позже даты ввода в работу.', start_date='Дата ввода в работу; не раньше даты ввода в эксплуатацию и не позже текущей даты.', decommission_date='Дата вывода из эксплуатации; позже даты ввода в эксплуатацию и заполнена только при статусе вывода.', status='Текущий статус оборудования: в работе, в ремонте, в простое или выведено из эксплуатации.', criticality='Уровень критичности оборудования от 1 до 5.', warranty_until='Дата окончания гарантии на оборудование.', passport_url='Ссылка на паспорт оборудования.'),
    'equipment_status_history': dict(status='Зафиксированный статус оборудования из разрешённого перечня.', changed_at='Дата и время изменения статуса.', changed_by='Идентификатор пользователя, изменившего статус.', reason='Причина изменения статуса оборудования.'),
    'maintenance_types': dict(interval_days='Периодичность вида ТО в днях; положительное число, если задано.', interval_hours='Периодичность вида ТО в часах наработки; положительное число, если задано.', planned_duration_hours='Плановая продолжительность ТО в часах; неотрицательная.', requires_shutdown='Признак необходимости остановки оборудования для ТО.'),
    'crews': dict(specialty='Специализация ремонтной бригады.'),
    'crew_members': dict(crew_id='Идентификатор бригады; пара бригада–пользователь уникальна.', user_id='Идентификатор участника бригады; пара бригада–пользователь уникальна.', joined_at='Дата вступления пользователя в бригаду.'),
    'materials': dict(sku='Уникальный артикул материала.', unit='Единица измерения материала; не может состоять только из пробелов.', stock='Текущий складской остаток в единицах материала; неотрицательный.', min_stock='Минимальный складской остаток; неотрицательный.', location='Место хранения материала на складе.', price='Цена единицы материала; неотрицательная.', supplier='Наименование поставщика материала.'),
    'maintenance_schedule': dict(planned_date='Плановая дата ТО; сочетание оборудования, вида ТО и даты уникально.', status='Статус пункта графика планового ТО из разрешённого перечня.', completed_date='Дата выполнения ТО; обязательна при статусе «Выполнено».'),
    'work_orders': dict(number='Уникальный номер заявки в формате Z-ГГГГ-НННН.', order_type='Тип заявки: плановая, аварийная или текущая.', schedule_id='Идентификатор связанного пункта графика планового ТО.', assigned_to='Идентификатор ответственного исполнителя заявки.', priority='Приоритет заявки: низкий, средний, высокий или критический.', status='Текущий статус заявки из разрешённого перечня.', title='Краткое название работ по заявке.', description='Подробное описание требуемых работ.', failure_reason='Причина неисправности; непустая для аварийной заявки.', planned_start='Плановая дата начала работ.', planned_end='Плановая дата окончания; строго позже начала, если обе даты заданы.', actual_start='Фактические дата и время начала работ.', actual_end='Фактические дата и время окончания; строго позже начала, если оба значения заданы.', downtime_hours='Длительность простоя оборудования в часах; неотрицательная, если задана.', completion_report='Отчёт о выполненных работах.', closed_at='Дата и время закрытия заявки.'),
    'work_order_materials': dict(material_id='Идентификатор материала; материал не повторяется в пределах заявки.', quantity='Количество материала по заявке; строго положительное.', unit_price='Цена единицы материала в заявке; неотрицательная.', cost='Стоимость материала по строке заявки; вычисляется выражением базы данных.'),
    'operation_log': dict(table_name='Имя таблицы, в которой выполнена операция.', record_id='Идентификатор изменённой записи.', operation='Вид операции: INSERT, UPDATE или DELETE.', old_values='Предыдущее состояние записи в формате JSONB.', new_values='Новое состояние записи в формате JSONB.'),
    'work_order_counters': dict(year='Год, для которого ведётся отдельный счётчик номеров заявок.', last_value='Последнее использованное значение годового счётчика; неотрицательное.'),
}
DESCRIPTIONS = {(table, col): SPECIFIC.get(table, {}).get(col, COMMON.get(col, '—'))
                for table, fields in FIELDS.items() for col in fields.split()}
for table, title in TABLES.items():
    for col in ('name', 'code', 'description'):
        if (table, col) in DESCRIPTIONS and col not in SPECIFIC.get(table, {}):
            DESCRIPTIONS[table, col] = {'name': 'Наименование', 'code': 'Уникальный код', 'description': 'Описание'}[col] + f' записи справочника «{title}».'


def query(sql):
    result = subprocess.run(['docker', 'exec', 'toirprof-postgres', 'psql', '-U', 'toirprof', '-d', 'toirprof', '-X', '-At', '-F', '\t', '-v', 'ON_ERROR_STOP=1', '-c', sql], capture_output=True, encoding='utf-8', check=True)
    return [json.loads(line) for line in result.stdout.splitlines() if line]


def main():
    columns = query("""SELECT row_to_json(x) FROM (
        SELECT c.relname AS table_name, a.attnum AS ordinal, a.attname AS column_name,
               format_type(a.atttypid,a.atttypmod) AS type, a.attnotnull AS required,
               pg_get_expr(d.adbin,d.adrelid) AS default_value, a.attgenerated AS generated
        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        JOIN pg_attribute a ON a.attrelid=c.oid
        LEFT JOIN pg_attrdef d ON d.adrelid=c.oid AND d.adnum=a.attnum
        WHERE n.nspname='public' AND c.relkind='r' AND a.attnum>0 AND NOT a.attisdropped
        ORDER BY c.relname,a.attnum) x""")
    constraints = query("""SELECT row_to_json(x) FROM (
        SELECT c.relname AS table_name, k.conname AS name, k.contype AS kind,
               k.conkey AS columns, pg_get_constraintdef(k.oid,true) AS definition,
               r.relname AS referenced_table,
               ARRAY(SELECT a.attname FROM unnest(k.confkey) WITH ORDINALITY u(num,pos)
                     JOIN pg_attribute a ON a.attrelid=k.confrelid AND a.attnum=u.num ORDER BY u.pos) AS referenced_columns
        FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid
        JOIN pg_namespace n ON n.oid=c.relnamespace
        LEFT JOIN pg_class r ON r.oid=k.confrelid
        WHERE n.nspname='public' ORDER BY c.relname,k.conname) x""")
    missing = [(c['table_name'], c['column_name']) for c in columns
               if (c['table_name'], c['column_name']) not in DESCRIPTIONS]
    if missing:
        print('WARNING: unmapped columns: ' + ', '.join(f'{t}.{c}' for t, c in missing), file=sys.stderr)
    unexpected = sorted({c['table_name'] for c in columns} - TABLES.keys())
    order = list(TABLES) + unexpected
    headers = ['№', 'Поле', 'Тип', 'Обяз.', 'По умолчанию', 'Ключ', 'Ограничение', 'Описание']
    lines = ['# Словарь данных ТОиР-Проф', '', f'Дата генерации: {dt.date.today().isoformat()}', '',
             'Источник: PostgreSQL 17, `toirprof-postgres`, база `toirprof`, схема `public`.',
             'PK — первичный ключ; FK — внешний ключ; UNIQUE — уникальность (в том числе составная).',
             'Обяз.: ✅ — NOT NULL; — — допускается NULL. Составные ограничения действуют на всю указанную группу полей.', '', '## Содержание', '']
    lines += [f'- [{table} — {TABLES.get(table, table)}](#{table})' for table in order]
    csv_rows = []
    def escape(value):
        return str(value).replace('&', '&amp;').replace('|', '&#124;').replace('<', '&lt;').replace('>', '&gt;').replace('\r', '').replace('\n', '<br>')
    for table in order:
        count = query(f'SELECT row_to_json(x) FROM (SELECT count(*) AS count FROM public."{table}") x')[0]['count']
        lines += ['', f'<a id="{table}"></a>', f'## {table} — {TABLES.get(table, table)} — строк: {count}', '',
                  '| ' + ' | '.join(headers) + ' |', '| ' + ' | '.join(['---'] * len(headers)) + ' |']
        for col in sorted((c for c in columns if c['table_name'] == table), key=lambda c: c['ordinal']):
            keys, checks = [], []
            for con in constraints:
                if con['table_name'] != table or col['ordinal'] not in (con['columns'] or []):
                    continue
                kind = con['kind']
                if kind == 'p': keys.append('PK ✅')
                elif kind == 'u':
                    keys.append('UNIQUE ✅')
                    checks.append(con['name'] + ': ' + con['definition'])
                elif kind == 'f':
                    pos = con['columns'].index(col['ordinal'])
                    keys.append('FK ✅ → ' + con['referenced_table'] + '.' + con['referenced_columns'][pos])
                elif kind == 'c': checks.append(con['name'] + ': ' + con['definition'])
            dtype = col['type'].replace('character varying', 'varchar').replace('timestamp with time zone', 'timestamptz')
            default = col['default_value'] or '—'
            if col['generated']: default = 'GENERATED ALWAYS AS (' + default + ') STORED'
            row = [col['ordinal'], col['column_name'], dtype, '✅' if col['required'] else '—', default,
                   '; '.join(keys) or '—', '; '.join(checks) or '—', DESCRIPTIONS.get((table, col['column_name']), '—')]
            lines.append('| ' + ' | '.join(map(escape, row)) + ' |')
            csv_rows.append([table, TABLES.get(table, table), count] + row)
    docs = Path(__file__).resolve().parents[1] / 'docs'
    docs.mkdir(parents=True, exist_ok=True)
    (docs / 'Словарь-данных.md').write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    with (docs / 'Словарь-данных.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream, delimiter=';', lineterminator='\n')
        writer.writerow(['Таблица', 'Название таблицы', 'Строк'] + headers)
        writer.writerows(csv_rows)
    print(f'Generated {len(order)} tables, {len(csv_rows)} columns: {docs}')


if __name__ == '__main__':
    main()
