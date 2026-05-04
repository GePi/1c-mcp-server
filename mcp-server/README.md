# mcp-server — MCP-обёртка над мсп_HTTP

Python-процесс, говорит с Claude Code/Desktop по протоколу MCP (stdio),
а с 1С — по нашему HTTP-API. Даёт Claude два типизированных инструмента:
`1c_query` и `1c_exec`.

## Зависимости

- Python 3.11+
- Пакеты: `mcp`, `httpx`, `python-dotenv` (см. `pyproject.toml`).

## Установка

В этой папке:

```bash
python -m venv .venv
source .venv/Scripts/activate   # Git Bash на Windows
# либо: .venv\Scripts\activate.bat в cmd
pip install -e .
```

Если делаешь без venv (системно) — просто `pip install -e .` в этой папке.

> Что физически делают эти три команды (`venv`, `activate`, `pip install -e .`)
> и в каких случаях их повторять — расписано в [`python-setup.md`](python-setup.md).

## Конфигурация

Создай `.env` рядом с `server.py` (шаблон — `.env.example`):

```
MCP_1C_URL=http://localhost/erp_3003_frpr/hs/mcp
MCP_1C_USER=ИмяПользователя1С
MCP_1C_PASSWORD=пароль
```

Это креды того же пользователя, что прописан в роли расширения с правом
«Использование» на `мсп_HTTP`. `.env` в `.gitignore`, в репо не уйдёт.

## Smoke-test (без MCP-клиента)

Прямой вызов функции — убедиться, что Python видит 1С:

```bash
python -c "from server import query_1c; print(query_1c('ВЫБРАТЬ 1 КАК Один'))"
```

Должен вернуться dict с `колонки`/`строки`/`количество`. Если 401/500 —
проблема в конфиге, а не в MCP.

## Подключение к Claude Code (один раз)

MCP-сервер общается с Claude Code по **stdio** — это значит, что отдельно
его запускать НЕ надо. Claude Code сам спавнит `python server.py` как
дочерний процесс при старте каждой сессии и убивает при выходе.

Регистрируем сервер в пользовательском конфиге Claude Code один раз:

```bash
claude mcp add 1c \
  --scope user \
  -- /c/projects/asutp/mcp-1c/mcp-server/.venv/Scripts/python.exe \
     /c/projects/asutp/mcp-1c/mcp-server/server.py
```

Если ставил без venv — `python` без пути:

```bash
claude mcp add 1c \
  --scope user \
  -- python /c/projects/asutp/mcp-1c/mcp-server/server.py
```

`--scope user` пишет в `~/.claude.json` — конфиг переживает перезагрузки.
Проверить — `claude mcp list`, должно быть `1c: ... ✓ Connected`.
В новой сессии Claude Code появятся инструменты `mcp__1c__1c_query` и
`mcp__1c__1c_exec`.

## После перезагрузки компьютера

Со стороны MCP — **ничего делать не надо**. Конфиг в `~/.claude.json` и
`.env` остались на диске; запускаешь Claude Code → сессия поднимается →
Claude сам стартует `server.py` → `claude mcp list` показывает `Connected`.

Что реально может «отвалиться» после ребута — это инфраструктура 1С,
а не MCP-обёртка:

| Симптом | Что проверить |
|---|---|
| `mcp list` показывает `Connected`, но первый же вызов `1c_query` падает с `ConnectError`/`ReadTimeout` | Apache (через который опубликован `hs/mcp`) не поднялся — `Get-Service Apache*` или вручную в services.msc |
| Тот же вызов отдаёт 500 от 1С с текстом про недоступную базу | Не запущен агент сервера 1С — `Get-Service "1C:Enterprise*"` |
| 401 Unauthorized | Креды в `.env` не побились (он на диске остаётся), скорее всего пользователь 1С заблокирован — смотреть журнал регистрации |

То есть алгоритм после ребута: открыл Claude Code → дёрнул `1c_query` с
`ВЫБРАТЬ 1`. Если ошибка — она про Apache/сервер 1С, не про Python.

Если правил `server.py` (или зависимости в `pyproject.toml`) — для того,
чтобы изменения подхватились, достаточно **перезапустить сессию Claude
Code** (`/exit` и заново). Перезагружать машину не надо.

## Если что-то не работает

- `claude mcp list` показывает сервер? Если нет — пересобери `add`.
- Smoke-test (см. выше) проходит? Если нет — проблема в `.env` / правах
  пользователя 1С / публикации сервиса; см. таблицу диагностики в корневом
  [`README.md`](../README.md).
- Сам MCP-сервер при запуске пишет в stderr — Claude Code их обычно
  показывает в `claude mcp` диагностике.

## Контракт инструментов

Полный контракт API на стороне 1С — в [`../API.md`](../API.md). MCP
просто проксирует тело туда и ответ обратно, никакой переработки.

Имена параметров MCP-инструментов — **ASCII** (`text`, `parameters`,
`code`, `result_from`); внутри функция мапит их в кириллические ключи,
которые ждёт 1С. Так пришлось сделать потому, что Anthropic API режет
ключи `input_schema.properties` по `^[a-zA-Z0-9_.-]{1,64}$`. В JSON-ответе
от 1С ключи остаются кириллическими (`колонки`, `строки`, `результат`).

Ссылки в параметрах и результатах ходят строкой `<Класс>.<Имя>:<UUID>`.
