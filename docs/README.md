# Документация ТОиР-Проф 2027

| Документ | Что внутри |
|---|---|
| [../PLAN.md](../PLAN.md) | полный план: баллы, архитектура, дорожная карта, приоритеты |
| [ARCHITECTURE.md](ARCHITECTURE.md) | стек, слои API, JWT/RBAC, жизненный цикл, SSE, соглашения |
| [SCORE-MAP.md](SCORE-MAP.md) | живая карта баллов и приоритетов |
| [SESSION-PLAYBOOK.md](SESSION-PLAYBOOK.md) | таймбокс сессии, демонстрация, аварийные решения |
| [CHANGE-LOG.md](CHANGE-LOG.md) | что изменилось в задании и что правили |
| [diagrams/](diagrams/) | UML: use case, activity ×2, class + README и рендер |
| [api/README.md](api/README.md) | краткое руководство по API и примеры curl |
| [api/openapi.json](api/openapi.json) | машинный контракт OpenAPI |
| [guides/РАЗВЁРТЫВАНИЕ.md](guides/РАЗВЁРТЫВАНИЕ.md) | установка с нуля, Docker, проблемы |
| [guides/РАБОТА-В-VSCODE.md](guides/РАБОТА-В-VSCODE.md) | запуск API, Desktop, Web и БД из VS Code без ручных PowerShell-команд |
| [guides/МАРШРУТ-ПО-КОДУ.md](guides/МАРШРУТ-ПО-КОДУ.md) | карта исходников и сквозной пример для объяснения преподавателю |
| [guides/РУКОВОДСТВО-ПОЛЬЗОВАТЕЛЯ.md](guides/РУКОВОДСТВО-ПОЛЬЗОВАТЕЛЯ.md) | роли, экраны, сценарии |
| [guides/ТЕСТИРОВАНИЕ.md](guides/ТЕСТИРОВАНИЕ.md) | стратегия, 5 unit-тестов, чек-листы, дефекты |
| [presentation/ПРЕЗЕНТАЦИЯ.md](presentation/ПРЕЗЕНТАЦИЯ.md) | слайды, демо на 7 минут, ответы экспертам |

## Быстрые ссылки

- Swagger: <http://127.0.0.1:8000/api/docs>
- OpenAPI JSON: <http://127.0.0.1:8000/api/openapi.json>
- Web dev: <http://localhost:5173>
- БД: `127.0.0.1:55433`, `toirprof` / пароль из `.env`

## Принцип

Документация — часть оцениваемого результата (модуль Г, 19 баллов), а не побочный продукт. Каждый документ отвечает на вопрос эксперта: «где это увидеть и как проверить».
