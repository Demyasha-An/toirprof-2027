"""Generate editable draw.io and standalone SVG ERDs from PostgreSQL catalogs.

Run: python tools/gen_erd.py --check
Requires the running toirprof-postgres container; Python standard library only.
"""
import argparse
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET
from html import escape


GROUPS = [
    ('Справочники', ['roles', 'workshops']),
    ('Пользователи и бригады', ['users', 'crews', 'crew_members']),
    ('Оборудование', ['equipment', 'equipment_status_history', 'maintenance_types']),
    ('Заявки и график', ['work_orders', 'maintenance_schedule']),
    ('Материалы', ['materials', 'work_order_materials']),
    ('Служебные', ['operation_log', 'work_order_counters']),
]
NAMES = dict(zip(
    ['roles', 'workshops', 'users', 'crews', 'crew_members', 'equipment',
     'equipment_status_history', 'maintenance_types', 'work_orders',
     'maintenance_schedule', 'materials', 'work_order_materials',
     'operation_log', 'work_order_counters'],
    ['Роли', 'Цеха', 'Пользователи', 'Ремонтные бригады', 'Состав бригад', 'Оборудование',
     'История статусов', 'Виды ТОиР', 'Заявки на ремонт и ТО',
     'График планового ТО', 'Материалы и ЗИП', 'Списание материалов',
     'Журнал операций', 'Счётчики номеров заявок']))


def query(sql):
    result = subprocess.run(
        ['docker', 'exec', 'toirprof-postgres', 'psql', '-X', '-At', '-F', '\t',
         '-v', 'ON_ERROR_STOP=1', '-U', 'toirprof', '-d', 'toirprof', '-c', sql],
        check=True, capture_output=True, encoding='utf-8')
    return json.loads(result.stdout)


def load():
    tables = query("""
        SELECT coalesce(json_agg(t ORDER BY name), '[]') FROM (
          SELECT c.relname AS name,
            (SELECT json_agg(a ORDER BY position) FROM (
              SELECT a.attnum AS position, a.attname AS name,
                format_type(a.atttypid,a.atttypmod) AS type,
                NOT a.attnotnull AS nullable,
                pg_get_expr(d.adbin,d.adrelid) AS default
              FROM pg_attribute a LEFT JOIN pg_attrdef d
                ON d.adrelid=a.attrelid AND d.adnum=a.attnum
              WHERE a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
            ) a) AS columns
          FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
          WHERE n.nspname='public' AND c.relkind='r'
        ) t;
    """)
    constraints = query("""
        SELECT coalesce(json_agg(t ORDER BY child,name), '[]') FROM (
          SELECT con.conname AS name, c.relname AS child, con.contype AS kind,
            p.relname AS parent, pg_get_constraintdef(con.oid) AS definition,
            ARRAY(SELECT a.attname FROM unnest(con.conkey) WITH ORDINALITY k(num,pos)
              JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum=k.num
              ORDER BY k.pos) AS child_cols,
            ARRAY(SELECT a.attname FROM unnest(con.confkey) WITH ORDINALITY k(num,pos)
              JOIN pg_attribute a ON a.attrelid=p.oid AND a.attnum=k.num
              ORDER BY k.pos) AS parent_cols
          FROM pg_constraint con JOIN pg_class c ON c.oid=con.conrelid
          JOIN pg_namespace n ON n.oid=c.relnamespace
          LEFT JOIN pg_class p ON p.oid=con.confrelid
          WHERE n.nspname='public' AND con.contype IN ('p','f','u','c')
        ) t;
    """)
    return {t['name']: t for t in tables}, constraints


def compact(value):
    return value.replace('character varying', 'varchar').replace(
        'timestamp with time zone', 'timestamptz').replace(
        'timestamp without time zone', 'timestamp').replace(', ', ',')


def generate(check=False):
    tables, constraints = load()
    fks = [c for c in constraints if c['kind'] == 'f']
    known = {t for _, names in GROUPS for t in names}
    if set(tables) != known:
        raise ValueError(f'Update domain mapping for schema changes: {set(tables) ^ known}')
    W, H, BW, RH = 2800, 1980, 690, 19
    boxes = {}
    for index, (_, names) in enumerate(GROUPS):
        x, y = 100 + (index % 3) * 900, 180 + (index // 3) * 950
        for name in names:
            height = 58 + RH * len(tables[name]['columns'])
            boxes[name] = (x, y, BW, height)
            y += height + 50
    model = ET.Element('mxGraphModel', page='1', pageWidth=str(W), pageHeight=str(H),
                       pageScale='1', grid='1', gridSize='10')
    root = ET.SubElement(model, 'root')
    ET.SubElement(root, 'mxCell', id='0')
    ET.SubElement(root, 'mxCell', id='1', parent='0')
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm" viewBox="0 0 {W} {H}">',
           '<title>ER-диаграмма — ТОиР-Проф (АО «ПМЗ»)</title>',
           '<desc>14 таблиц PostgreSQL 17. Связи направлены от родителя к потомку; лапка у потомка. Полные ограничения и значения по умолчанию доступны в подсказках.</desc>',
           '<rect width="100%" height="100%" fill="white"/>',
           '<g font-family="Arial, sans-serif" font-size="16" fill="#182c3d">']

    def text(x, y, value, size=16, bold=False):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{"bold" if bold else "normal"}">{escape(value)}</text>')

    def vertex(ident, value, x, y, w, h, style):
        cell = ET.SubElement(root, 'mxCell', id=ident, value=value, vertex='1', parent='1', style=style)
        ET.SubElement(cell, 'mxGeometry', x=str(x), y=str(y), width=str(w), height=str(h), **{'as': 'geometry'})
        return cell

    title = 'ER-диаграмма — ТОиР-Проф (АО «ПМЗ»)'
    vertex('title', title, 100, 20, 2300, 50, 'text;html=0;fontSize=30;fontStyle=1;align=left;')
    text(100, 57, title, 30, True)
    legend = 'PK — первичный ключ • FK — внешний ключ • UQ — уникальность • * — NOT NULL • ○ — NULL • 1 → «лапка» — родитель → потомки'
    vertex('legend', legend, 100, 82, 2300, 38, 'rounded=1;whiteSpace=wrap;html=0;fontSize=16;fillColor=#eef4fa;')
    text(110, 107, legend)
    for index, (label, _) in enumerate(GROUPS):
        x, y = 100 + index % 3 * 900, 146 + index // 3 * 950
        vertex(f'section-{index}', label, x, y - 15, BW, 30, 'text;html=0;fontSize=23;fontStyle=1;align=left;')
        text(x, y + 8, label, 23, True)

    # Routes occupy side gutters and horizontal corridors, never entity interiors.
    edge_ids = []
    for i, fk in enumerate(fks):
        parent, child = fk['parent'], fk['child']
        px, py, pw, ph = boxes[parent]
        cx, cy, cw, ch = boxes[child]
        sy, ey = py + 29, cy + 29
        gx, hx = px + pw + 18 + i * 2, cx + cw + 18 + i * 2
        lane = 122 + i * 0.4
        points = [(px + pw, sy), (gx, sy), (gx, lane), (hx, lane), (hx, ey), (cx + cw, ey)]
        ident = 'fk-' + fk['child'] + '-' + fk['name']
        edge_ids.append(ident)
        cell = ET.SubElement(root, 'mxCell', id=ident, value='', edge='1', parent='1',
            source='entity-' + parent, target='entity-' + child,
            style='edgeStyle=orthogonalEdgeStyle;rounded=0;html=0;startArrow=ERone;startFill=0;endArrow=ERmany;endFill=0;strokeColor=#6b8299;strokeWidth=1;exitX=1;exitY=0;exitDx=0;exitDy=29;entryX=1;entryY=0;entryDx=0;entryDy=29;')
        cell.set('tooltip', fk['name'] + ': ' + fk['definition'])
        geo = ET.SubElement(cell, 'mxGeometry', relative='1', **{'as': 'geometry'})
        arr = ET.SubElement(geo, 'Array', **{'as': 'points'})
        for x, y in points[1:-1]:
            ET.SubElement(arr, 'mxPoint', x=str(x), y=str(y))
        svg.append(f'<g fill="none" stroke="#6b8299" stroke-width="1.2"><title>{escape(fk["name"] + ": " + fk["definition"])}</title><polyline points="' + ' '.join(f'{x},{y}' for x, y in points) + '"/>')
        svg.append(f'<path d="M {px+pw+9},{sy-6} v 12 M {cx+cw},{ey-7} L {cx+cw+13},{ey} L {cx+cw},{ey+7} M {cx+cw},{ey} h 13"/></g>')

    for name in sorted(tables):
        table = tables[name]
        x, y, w, h = boxes[name]
        relevant = [c for c in constraints if c['child'] == name]
        tooltip = '\n'.join(c['name'] + ': ' + c['definition'] for c in relevant)
        cell = vertex('entity-' + name, '', x, y, w, h,
                      'rounded=0;fillColor=#ffffff;strokeColor=#34546e;container=1;collapsible=0;')
        cell.set('tooltip', tooltip)
        svg.append(f'<g><title>{escape(tooltip)}</title><rect x="{x}" y="{y}" width="{w}" height="{h}" fill="white" stroke="#34546e"/><rect x="{x}" y="{y}" width="{w}" height="54" fill="#e6eff7"/>')
        lines = [(name, 22, True), (NAMES[name], 43, False)]
        for col_index, col in enumerate(table['columns']):
            marks = [label for kind, label in [('p', 'PK'), ('f', 'FK'), ('u', 'UQ')]
                     if any(c['kind'] == kind and col['name'] in c['child_cols'] for c in relevant)]
            line = f'{"/".join(marks) or "·":<5} {col["name"]} : {compact(col["type"])} {"○" if col["nullable"] else "*"}'
            lines.append((line, 73 + col_index * RH, False))
        for j, (line, dy, bold) in enumerate(lines):
            label = vertex(f'attr-{name}-{j}', line, 10, dy - 17, w - 20, 20,
                           f'text;html=0;align=left;verticalAlign=middle;fontSize=16;fontStyle={1 if bold else 0};spacing=0;')
            label.set('parent', 'entity-' + name)
            if j >= 2:
                col = table['columns'][j-2]
                detail = f'{col["name"]}: {col["type"]}; nullable={col["nullable"]}; default={col["default"]}'
                label.set('tooltip', detail)
                svg.append(f'<g><title>{escape(detail)}</title>')
            text(x + 10, y + dy - 2, line, 16, bold)
            if j >= 2:
                svg.append('</g>')
        svg.append('</g>')
    svg.append('</g></svg>')
    if check:
        actual = [c.get('id') for c in root if c.get('edge') == '1']
        if len(actual) != len(fks) or set(actual) != set(edge_ids) or len(set(actual)) != len(actual):
            raise AssertionError('Every FK must have exactly one edge')
    out = Path(__file__).resolve().parents[1] / 'docs'
    out.mkdir(exist_ok=True)
    mxfile = ET.Element('mxfile', host='app.diagrams.net')
    diagram = ET.SubElement(mxfile, 'diagram', id='toirprof-erd', name='ТОиР-Проф')
    diagram.append(model)
    ET.indent(mxfile)
    (out / 'ERD.drawio').write_text(ET.tostring(mxfile, encoding='unicode') + '\n', encoding='utf-8', newline='\n')
    (out / 'ERD.svg').write_text('\n'.join(svg) + '\n', encoding='utf-8', newline='\n')
    print(f'Tables: {len(tables)}; columns: {sum(len(t["columns"]) for t in tables.values())}; edges: {len(fks)}; constraints: {len(constraints)}; check: {check}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Verify exactly one edge per FK')
    generate(parser.parse_args().check)
