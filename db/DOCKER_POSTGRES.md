# PostgreSQL 17 в Docker

Рабочая папка PowerShell — корень репозитория (дальше используется `db/compose.yaml`). Требуется запущенный Docker Desktop (Linux containers).

## Подключение

- Хост: `127.0.0.1`, порт: `55433`
- База и пользователь: `toirprof`
- Пароль: `POSTGRES_PASSWORD` в корневом `.env` (источник истины; `db/.env` синхронизирует `scripts/bootstrap.ps1`). Не публикуйте и не добавляйте эти файлы в Git.
- Контейнер: `toirprof-postgres`; постоянный том: `toirprof-postgres-data`.

Для новой установки скопируйте `.env.example` в `.env` и задайте случайный стойкий пароль (или просто запустите `scripts/bootstrap.ps1` — он сгенерирует секреты). Существующий `.env` уже содержит сгенерированный локальный пароль.

```powershell
docker compose --env-file .env -f db/compose.yaml up -d --wait --wait-timeout 120
docker compose --env-file .env -f db/compose.yaml ps
```

`--env-file .env` обязателен при запуске из корня: иначе compose прочитает `db/.env`.

## Схема (однократно, только для пустой базы)

Автоматического init-монтирования нет: перезапуск контейнера не применяет схему повторно. Применять нужно только существующий `sql/01_schema.sql`, без seed, функций и триггерных скриптов.

Текущий статус: **работает**. Образ получен из зеркала `mirror.gcr.io` (Docker Hub из этой сети недоступен: TLS handshake timeout). Контейнер `toirprof-postgres` запущен, healthcheck зелёный, `sql/01_schema.sql` применён однократно, проверен смоук-тестом `sql/_smoke_test.sql` — 22 из 22 проверок пройдены на PostgreSQL 17.11.

```powershell
docker exec toirprof-postgres psql -X -q -U toirprof -d toirprof -v ON_ERROR_STOP=1 -f /sql/01_schema.sql
```

Каталог `db/sql` смонтирован в контейнер как `/sql` (read-only), поэтому `docker cp` не нужен: файл читается внутри контейнера, кодировка не зависит от консоли PowerShell. Не выполняйте схему повторно на заполненной базе.

TCP-подключение с запросом пароля:

```powershell
docker exec -it toirprof-postgres psql -X -h 127.0.0.1 -U toirprof -d toirprof -W
# При установленном на Windows psql:
psql -X -h 127.0.0.1 -p 55433 -U toirprof -d toirprof -W
```

`docker compose stop` останавливает сервис, `docker compose down` удаляет контейнер/сеть, но сохраняет данные в томе. Не используйте `down -v`: это удалит данные. Изменение пароля в `.env` не меняет пароль уже созданного пользователя в существующем томе.
