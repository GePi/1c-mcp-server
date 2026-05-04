"""MCP server wrapping the 1C мсп_HTTP API (query + exec)."""
from __future__ import annotations

import base64
import os
from typing import Any

import httpx
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

load_dotenv()

URL = os.environ["MCP_1C_URL"].rstrip("/")
USER = os.environ["MCP_1C_USER"]
PASSWORD = os.environ["MCP_1C_PASSWORD"]

# 1С 8.3.24+ ожидает Basic auth в UTF-8 (не CP1251), поэтому base64 считаем сами,
# не полагаясь на httpx.BasicAuth (он и так UTF-8, но явный пересчёт надёжнее).
_token = base64.b64encode(f"{USER}:{PASSWORD}".encode("utf-8")).decode("ascii")
_headers = {
    "Authorization": f"Basic {_token}",
    "Content-Type": "application/json; charset=utf-8",
}

_client = httpx.Client(timeout=120.0, headers=_headers)
_mcp = FastMCP("1c-mcp")


def _call(path: str, body: dict[str, Any]) -> dict[str, Any]:
    r = _client.post(f"{URL}{path}", json=body)
    # 1С отдаёт JSON и при 200, и при 500 (envelope {ошибка, тип, трассировка}).
    # Пробрасываем тело как есть, чтобы Claude видел структуру и реагировал.
    try:
        return r.json()
    except ValueError:
        return {
            "ошибка": r.text or "<пустой ответ>",
            "тип": "ОшибкаТранспорта",
            "трассировка": f"HTTP {r.status_code}",
        }


@_mcp.tool(name="1c_query")
def query_1c(
    text: str,
    parameters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run a 1C query-language query against the test database (read-only intent).

    Returns {"колонки": [str, ...], "строки": [{...}, ...], "количество": int}
    on success, or {"ошибка", "тип", "трассировка"} on failure.

    Parameter conventions for the `parameters` map:
      - Numbers / booleans pass through.
      - Strings of form "<Класс>.<Имя>:<UUID>" (e.g.
        "Справочник.БизнесРегионы:502a268f-dc42-11e4-92f1-0050568b35ac")
        are resolved to a 1C ref via ПолучитьСсылку(...). Supported classes:
        Справочник, Документ, Перечисление, ПланВидовХарактеристик, ПланСчетов,
        ПланВидовРасчета, БизнесПроцесс, Задача.
      - Strings in ISO-8601 (length >= 19, e.g. "2026-01-01T00:00:00") parse as
        dates.
      - Other strings stay as strings.

    Refs in returned rows use the same "<ПолноеИмя>:<UUID>" string format —
    you can pass them straight back as parameter values.
    """
    body: dict[str, Any] = {"текст": text}
    if parameters is not None:
        body["параметры"] = parameters
    return _call("/query", body)


@_mcp.tool(name="1c_exec")
def exec_1c(
    code: str,
    result_from: str | None = None,
) -> dict[str, Any]:
    """Execute arbitrary BSL code in the 1C test database. Use for introspection
    and ad-hoc evaluation that pure query language can't express (metadata,
    object methods, computed expressions).

    Args:
      code: BSL statements, executed via Выполнить(). May declare local
        variables, call any 1C API.
      result_from: optional BSL EXPRESSION (not just a name) to evaluate AFTER
        the statements; its serialized value goes into the response. Variables
        declared inside `code` ARE visible here — both run in the same Выполнить.

    Returns {"результат": <serialized value>} on success, or
    {"ошибка", "тип", "трассировка"} on failure. If `result_from` is omitted,
    returns {"результат": null}.

    Serialization rules: primitives pass through; refs become
    "<ПолноеИмя>:<UUID>" strings (empty refs → null); dates ISO-8601;
    Структура/Соответствие → object; Массив/СписокЗначений → array;
    ТаблицаЗначений → array of objects; opaque types → {"тип", "представление"}.
    """
    body: dict[str, Any] = {"код": code}
    if result_from is not None:
        body["результат_из"] = result_from
    return _call("/exec", body)


def main() -> None:
    _mcp.run()


if __name__ == "__main__":
    main()
