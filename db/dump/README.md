# Дамп базы `toirprof`

Снято с живой базы **10.11.2026**, PostgreSQL 17.11, контейнер `toirprof-postgres`.

| Файл | Формат | Размер | Что внутри |
|---|---|---|---|
| `toirprof_2026-11-10_full.sql` | plain SQL, UTF-8 без BOM | 146 862 Б | схема + данные + функции + триггеры |
| `toirprof_2026-11-10_full.dump` | custom (`pg_dump -Fc -Z 9`) | 109 698 Б | то же, сжато, для `pg_restore` |
| `toirprof_2026-11-10_schema.sql` | plain SQL, только схема | 72 538 Б | без данных — для сдачи как DDL |

Содержимое `full.sql`: **14 `COPY`-блоков**, 20 `CREATE TRIGGER`,
15 `CREATE FUNCTION`, кириллица сохранена (проверено по `maintenance_types`).

---

## Проверка, что дамп рабочий

Оба формата восстановлены в отдельные базы и сверены построчно — все 14 таблиц
совпали по количеству строк:

| Таблица | Строк |
|---|---|
| `roles` | 5 |
| `workshops` | 3 |
| `maintenance_types` | 6 |
| `users` | 16 |
| `crews` | 3 |
| `crew_members` | 9 |
| `equipment` | 16 |
| `equipment_status_history` | 16 |
| `maintenance_schedule` | 22 |
| `materials` | 10 |
| `work_orders` | 14 |
| `work_order_materials` | 8 |
| `operation_log` | 78 |
| `work_order_counters` | 2 |

После восстановления из `.dump`: 14 таблиц, 37 строк в `information_schema.triggers`
(20 триггеров, часть на несколько событий), 15 функций (12 триггерных + 3 по критериям).

---

## Как восстановить

### Из plain SQL

```powershell
cd Задание-БД-сессия-1\04-Пакет-БД

docker cp .\dump\toirprof_2026-11-10_full.sql toirprof-postgres:/tmp/restore.sql
docker exec toirprof-postgres psql -X -U toirprof -d postgres -c "CREATE DATABASE toirprof_restored;"
docker exec toirprof-postgres psql -X -U toirprof -d toirprof_restored -v ON_ERROR_STOP=1 -f /tmp/restore.sql
```

### Из custom-дампа

```powershell
docker cp .\dump\toirprof_2026-11-10_full.dump toirprof-postgres:/tmp/restore.dump
docker exec toirprof-postgres psql -X -U toirprof -d postgres -c "CREATE DATABASE toirprof_restored;"
docker exec toirprof-postgres pg_restore -U toirprof -d toirprof_restored --no-owner /tmp/restore.dump
```

### Только схема (пустая база под правки на сессии)

```powershell
docker cp .\dump\toirprof_2026-11-10_schema.sql toirprof-postgres:/tmp/schema.sql
docker exec toirprof-postgres psql -X -U toirprof -d postgres -c "CREATE DATABASE toirprof_restored;"
docker exec toirprof-postgres psql -X -U toirprof -d toirprof_restored -v ON_ERROR_STOP=1 -f /tmp/schema.sql
```

---

## Замечания

- `docker cp` + `psql -f` обязательны. Текстовый конвейер PowerShell портит
  UTF-8, а кириллица стоит внутри `CHECK`-ограничений и в данных.
- `full.sql` содержит `CREATE DATABASE`-независимый набор объектов: восстанавливать
  только в **пустую** базу, иначе часть объектов уже существует и psql выдаст
  ошибки (при `ON_ERROR_STOP=1` — прервётся).
- Владелец объектов в дампе — `toirprof`. При восстановлении под другим
  пользователем добавляйте `--no-owner` (для `pg_restore`).

## Как снять заново

```powershell
cd Задание-БД-сессия-1\04-Пакет-БД
$stamp = Get-Date -Format "yyyy-MM-dd"

docker exec toirprof-postgres pg_dump -U toirprof -d toirprof -Fp --encoding=UTF8 -f /tmp/full.sql
docker exec toirprof-postgres pg_dump -U toirprof -d toirprof -Fc -Z 9 -f /tmp/full.dump
docker exec toirprof-postgres pg_dump -U toirprof -d toirprof -Fp -s --encoding=UTF8 -f /tmp/schema.sql

docker cp toirprof-postgres:/tmp/full.sql   ".\dump\toirprof_${stamp}_full.sql"
docker cp toirprof-postgres:/tmp/full.dump  ".\dump\toirprof_${stamp}_full.dump"
docker cp toirprof-postgres:/tmp/schema.sql ".\dump\toirprof_${stamp}_schema.sql"
docker exec toirprof-postgres rm -f /tmp/full.sql /tmp/full.dump /tmp/schema.sql
```
