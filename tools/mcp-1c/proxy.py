#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""MCP-проксі для 1С 8.3.13 без розширення й веб-сервера.

MCP-клієнт (Claude Code, Claude Desktop) запускає цей скрипт як stdio-сервер.
Запити до 1С кладуться файлами в <папка обміну>\\in\\<id>.json, відповіді
забираються з <папка обміну>\\out\\<id>.json. Файли обробляє зовнішня обробка
MCP_Агент (tools\\mcp-1c\\epf), відкрита в сеансі 1С: форма опитує папку таймером.

Ідея транспорту «через папку» — з проєкту vladimir-kharin/1c_mcp (MIT); код власний,
без залежностей (лише стандартна бібліотека).

Змінні середовища:
  MCP_FILE_EXCHANGE_DIR  папка обміну (типово <TEMP>\\mcp1c)
  MCP_FILE_TIMEOUT       скільки чекати відповідь 1С, с (типово 30)
  MCP_FILE_POLL_INTERVAL як часто перевіряти відповідь, с (типово 0.2)

Самоперевірка без MCP-клієнта:  python proxy.py --call metadata "{\"kind\": \"Справочники\"}"
"""

import json
import os
import sys
import tempfile
import time
import uuid

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "mcp-1c-folder", "version": "0.1.0"}

EXCHANGE_DIR = os.environ.get("MCP_FILE_EXCHANGE_DIR") or os.path.join(tempfile.gettempdir(), "mcp1c")
TIMEOUT = float(os.environ.get("MCP_FILE_TIMEOUT", "30"))
POLL = float(os.environ.get("MCP_FILE_POLL_INTERVAL", "0.2"))

TOOLS = [
    {
        "name": "metadata",
        "description": (
            "Метадані відкритої бази 1С (читання). Без аргументів — види метаданих і кількість об'єктів; "
            "kind — перелік об'єктів виду (Справочники, Документы, РегистрыСведений, ...); "
            "name — повний опис об'єкта за повним ім'ям (наприклад Справочник.Номенклатура): "
            "реквізити, табличні частини, виміри, ресурси, значення переліку."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "description": "Вид метаданих у множині: Справочники, Документы, ..."},
                "name": {"type": "string", "description": "Повне ім'я об'єкта: Справочник.Имя"},
            },
        },
    }
]


def log(msg):
    sys.stderr.write("[mcp-1c] %s\n" % msg)
    sys.stderr.flush()


def call_agent(tool, arguments):
    """Покласти запит у in\\, дочекатись відповіді в out\\. Повертає (ok, result|error)."""
    in_dir = os.path.join(EXCHANGE_DIR, "in")
    out_dir = os.path.join(EXCHANGE_DIR, "out")
    os.makedirs(in_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)

    request_id = uuid.uuid4().hex
    request_file = os.path.join(in_dir, request_id + ".json")
    response_file = os.path.join(out_dir, request_id + ".json")

    tmp = request_file + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"tool": tool, "arguments": arguments or {}}, fh, ensure_ascii=False)
    os.replace(tmp, request_file)  # агент бере лише *.json, тож частково записаний файл йому не видно

    deadline = time.time() + TIMEOUT
    while time.time() < deadline:
        if os.path.isfile(response_file):
            try:
                with open(response_file, "r", encoding="utf-8-sig") as fh:
                    response = json.load(fh)
            except (ValueError, OSError):
                time.sleep(POLL)  # файл щойно з'явився, ще дописується
                continue
            try:
                os.remove(response_file)
            except OSError:
                pass
            if response.get("ok"):
                return True, response.get("result")
            return False, response.get("error") or "помилка агента 1С"
        time.sleep(POLL)

    try:
        os.remove(request_file)  # запит не підхопили — не лишати його висіти
    except OSError:
        pass
    return False, (
        "Агент 1С не відповів за %g с. Відкрийте обробку MCP_Агент у сеансі 1С, "
        "вкажіть папку обміну %s і натисніть «Старт»." % (TIMEOUT, EXCHANGE_DIR)
    )


def handle(message):
    """Обробити одне повідомлення JSON-RPC. Повертає відповідь або None (для сповіщень)."""
    method = message.get("method")
    msg_id = message.get("id")
    is_notification = "id" not in message

    if method == "initialize":
        params = message.get("params") or {}
        result = {
            "protocolVersion": params.get("protocolVersion") or PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": SERVER_INFO,
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        params = message.get("params") or {}
        name = params.get("name")
        if name not in [t["name"] for t in TOOLS]:
            return {"jsonrpc": "2.0", "id": msg_id,
                    "error": {"code": -32602, "message": "Невідомий інструмент: %s" % name}}
        ok, payload = call_agent(name, params.get("arguments"))
        text = json.dumps(payload, ensure_ascii=False, indent=2) if ok else str(payload)
        result = {"content": [{"type": "text", "text": text}], "isError": not ok}
    elif is_notification:
        return None  # notifications/initialized та інші сповіщення відповіді не мають
    else:
        return {"jsonrpc": "2.0", "id": msg_id,
                "error": {"code": -32601, "message": "Метод не підтримується: %s" % method}}

    if is_notification:
        return None
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def serve_stdio():
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    log("запущено, папка обміну: %s" % EXCHANGE_DIR)
    for line in sys.stdin:
        line = line.strip().lstrip("\ufeff")  # PowerShell додає BOM до першого рядка stdin
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            log("не JSON: %r" % line[:200])
            continue
        try:
            response = handle(message)
        except Exception as exc:  # одна помилка не повинна валити сервер
            log("помилка обробки: %r" % exc)
            response = {"jsonrpc": "2.0", "id": message.get("id"),
                        "error": {"code": -32603, "message": str(exc)}}
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--call":
        sys.stdout.reconfigure(encoding="utf-8")
        arguments = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
        ok, payload = call_agent(sys.argv[2], arguments)
        print(json.dumps(payload, ensure_ascii=False, indent=2) if ok else "ПОМИЛКА: %s" % payload)
        sys.exit(0 if ok else 1)
    serve_stdio()


if __name__ == "__main__":
    main()
