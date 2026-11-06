#!/usr/bin/env python3
"""Офлайн-довідка API платформи 1С:Підприємство 8.3 (Синтакс-Помічник 8.3.13).

Режим сумісності: береться з .v8-project.json (compatibilityMode, типово
Version8_2_13). Усе, що Синтакс-Помічник позначає «Доступен, начиная с версии
8.3.X», вважається НЕДОСТУПНИМ у режимі сумісності 8.2.13 — `check` повертає
код 2, `scan` показує такі виклики в модулях.

Індекс: index.json (поруч) — 23 619 записів: методи, властивості, події,
конструктори, поля, об'єкти. Джерело: shcntx_ru.hbk з інсталяції платформи,
розібраний extract-hbk.py.

Приклади:
    python platform83.py search СтрШаблон
    python platform83.py search HTTPСервис --kind methods --limit 20
    python platform83.py check ПрочитатьJSON
    python platform83.py syntax ЗаписатьJSON
    python platform83.py show ТаблицаЗначений --full
    python platform83.py members ТаблицаЗначений
    python platform83.py stats
    python platform83.py scan ..\\..\\src\\acc\\CommonModules   # виклики, недоступні в режимі сумісності
    python platform83.py check СтрШаблон --compat 8.3.6       # інший режим явно
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
INDEX = os.path.join(HERE, "index.json")
CACHE = None


def load() -> list[dict]:
    global CACHE
    if CACHE is None:
        if not os.path.exists(INDEX):
            sys.exit(f"Нет индекса: {INDEX}. Соберите: python extract-hbk.py && python build-index.py")
        with open(INDEX, encoding="utf-8") as handle:
            CACHE = json.load(handle)
        apply_compat_since(CACHE)
    return CACHE


def apply_compat_since(rows: list[dict]) -> None:
    """Довідка 8.3.13 не має «Доступен, начиная с версии» — дописуємо версії з compat-since.json."""
    path = os.path.join(HERE, "compat-since.json")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8-sig") as handle:
        since = {k.lower(): v for k, v in json.load(handle).get("since", {}).items()}
    for row in rows:
        name = (row.get("name") or "").split(".")[-1].lower()
        if not row.get("since") and name in since:
            row["since"] = f"Доступен, начиная с версии {since[name]} (ручний перелік compat-since.json)"


ROOT = os.path.dirname(os.path.dirname(HERE))
RE_VER = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?")
# Синтаксис мови, якого немає в 8.3.13 зовсім (з'явився в 8.3.18) — у Синтакс-Помічнику 8.3.13 його немає
LANG_ABSENT = {
    "асинх": "Асинх — асинхронні функції з'явилися в 8.3.18",
    "async": "Async — асинхронні функції з'явилися в 8.3.18",
    "ждать": "Ждать — з'явилося в 8.3.18",
    "await": "Await — з'явилося в 8.3.18",
}


def ver_tuple(text: str):
    m = RE_VER.search(text or "")
    if not m:
        return None
    return tuple(int(x or 0) for x in m.groups())


def project_compat() -> str:
    """'Version8_2_13' з .v8-project.json → '8.2.13'."""
    path = os.path.join(ROOT, ".v8-project.json")
    try:
        with open(path, encoding="utf-8-sig") as handle:
            mode = json.load(handle).get("compatibilityMode", "Version8_2_13")
    except (OSError, ValueError):
        mode = "Version8_2_13"
    return mode.replace("Version", "").replace("_", ".")


def too_new(row: dict, compat: tuple):
    """Версія, з якої доступний запис, якщо вона новіша за режим сумісності; інакше None."""
    since = ver_tuple(row.get("since", ""))
    if since and since > compat:
        return ".".join(str(x) for x in since)
    return None


def lower(value: str) -> str:
    return (value or "").lower()


def rank(row):
    """Глобальный контекст и методы — выше одноимённых членов объектов."""
    global_first = 0 if "контекст" in lower(row.get("parent_title")) or "context" in lower(row.get("parent")) else 1
    order = {"methods": 0, "object": 1, "ctors": 2, "properties": 3, "events": 4}
    return (global_first, order.get(row["kind"], 9), len(row["syntax"] or ""))


def dedupe(rows):
    """Убирает повторы одной и той же записи из разных веток дерева."""
    seen = set()
    result = []
    for row in rows:
        key = (row["name"], row["kind"], row["syntax"])
        if key in seen:
            continue
        seen.add(key)
        result.append(row)
    return result


def match(row: dict, query: str) -> bool:
    needle = lower(query)
    return needle in lower(row["name"]) or needle in lower(row["en"]) or needle in lower(row["title"])


def print_row(row: dict, full: bool = False, index: int | None = None) -> None:
    prefix = f"{index:>5}. " if index is not None else ""
    name = row["name"] or row["title"]
    en = f" ({row['en']})" if row["en"] else ""
    kind = row["kind"]
    print(f"{prefix}{name}{en}  [{kind}]")
    if row["syntax"]:
        print(f"       синтаксис: {row['syntax']}")
    if row["availability"]:
        print(f"       доступность: {row['availability']}")
    if row["since"]:
        print(f"       {row['since']}")
    if row["returns"]:
        print(f"       возвращает: {row['returns']}")
    if full:
        if row["parent"]:
            print(f"       объект: {row['parent']}")
        if row["description"]:
            text = row["description"]
            print(f"       описание: {text}")
        print(f"       страница: {row['id']}")
    print()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Офлайн-довідка API платформи 1С 8.3")
    sub = parser.add_subparsers(dest="cmd", required=True)

    search = sub.add_parser("search", help="поиск по имени/английскому имени/заголовку")
    search.add_argument("query")
    search.add_argument("--kind", default="", help="methods | properties | events | ctors | fields | object")
    search.add_argument("--limit", type=int, default=15)
    search.add_argument("--full", action="store_true")

    check = sub.add_parser("check", help="есть ли такое имя в платформе (код 1 — нет, код 2 — недоступно в режиме совместимости)")
    check.add_argument("name")
    check.add_argument("--compat", default="", help="режим совместимости, напр. 8.2.13 (по умолчанию из .v8-project.json)")

    scan = sub.add_parser("scan", help="найти в .bsl вызовы, недоступные в режиме совместимости")
    scan.add_argument("path", help="файл .bsl или каталог")
    scan.add_argument("--compat", default="")

    syntax = sub.add_parser("syntax", help="только сигнатура")
    syntax.add_argument("name")

    show = sub.add_parser("show", help="полная карточка")
    show.add_argument("name")
    show.add_argument("--full", action="store_true")

    members = sub.add_parser("members", help="методы/свойства/события объекта")
    members.add_argument("object_name")
    members.add_argument("--kind", default="")

    sub.add_parser("stats", help="размеры и виды записей")

    args = parser.parse_args(argv)
    rows = load()

    if args.cmd == "stats":
        kinds = {}
        for row in rows:
            kinds[row["kind"]] = kinds.get(row["kind"], 0) + 1
        print("записей:", len(rows))
        for kind, count in sorted(kinds.items(), key=lambda item: -item[1]):
            print(f"  {kind:12} {count}")
        return 0

    if args.cmd == "search":
        found = dedupe([row for row in rows if match(row, args.query)])
        if args.kind:
            found = [row for row in found if row["kind"] == args.kind]
        found.sort(key=lambda row: (row["kind"] != "methods", len(row["name"]), row["name"]))
        if not found:
            print("ничего не найдено")
            return 1
        for index, row in enumerate(found[: args.limit], 1):
            print_row(row, args.full, index)
        if len(found) > args.limit:
            print(f"… всего {len(found)}, показано {args.limit}")
        return 0

    if args.cmd == "check":
        exact = sorted(dedupe([row for row in rows if lower(row["name"]) == lower(args.name) or lower(row["en"]) == lower(args.name)]), key=rank)
        lang = LANG_ABSENT.get(lower(args.name))
        if lang:
            print(f"нет в 8.3.13: {lang}")
            return 1
        if exact:
            compat_s = args.compat or project_compat()
            compat = ver_tuple(compat_s)
            kinds = sorted({row["kind"] for row in exact})
            newer = [v for v in (too_new(row, compat) for row in exact) if v]
            if newer and len(newer) == len(exact):
                print(f"есть в платформе, но НЕДОСТУПНО в режиме совместимости {compat_s}: {args.name} "
                      f"({', '.join(kinds)}; доступно с {min(newer, key=ver_tuple)})")
                return 2
            print(f"есть: {args.name} ({', '.join(kinds)})")
            if newer:
                print(f"  внимание: часть вариантов доступна только с {min(newer, key=ver_tuple)} — проверьте `show {args.name}`")
            return 0
        partial = [row for row in rows if match(row, args.name)][:5]
        print(f"нет точного совпадения: {args.name}")
        if partial:
            print("похожие:", ", ".join(f"{row['name']}[{row['kind']}]" for row in partial))
        return 1

    if args.cmd == "scan":
        return scan_path(rows, args.path, args.compat or project_compat())

    if args.cmd == "syntax":
        exact = sorted(dedupe([row for row in rows if lower(row["name"]) == lower(args.name) or lower(row["en"]) == lower(args.name)]), key=rank)
        if not exact:
            print(f"нет такого имени: {args.name}")
            return 1
        for row in exact:
            owner = row.get("parent_title") or row.get("parent") or ""
            print(f"{row['name']} [{row['kind']}, {owner}]: {row['syntax'] or '(без синтаксиса)'}")
        return 0

    if args.cmd == "show":
        exact = sorted(dedupe([row for row in rows if lower(row["name"]) == lower(args.name) or lower(row["en"]) == lower(args.name)]), key=rank)
        if not exact:
            print(f"нет такого имени: {args.name}")
            return 1
        for row in exact:
            print_row(row, full=True)
        return 0

    if args.cmd == "members":
        target = lower(args.object_name)
        found = [
            row for row in rows
            if lower(row.get("parent")) == target or lower(row.get("parent_title")) == target
        ]
        found = dedupe(found)
        if args.kind:
            found = [row for row in found if row["kind"] == args.kind]
        if not found:
            print(f"нет членов для объекта: {args.object_name}")
            return 1
        by_kind = {}
        for row in found:
            by_kind.setdefault(row["kind"], []).append(row["name"])
        for kind, names in sorted(by_kind.items()):
            print(f"\n{kind} ({len(names)}):")
            print("  " + ", ".join(sorted(set(names))))
        return 0

    return 1


RE_COMMENT = re.compile(r"//.*")
RE_STRING = re.compile(r'"(?:[^"]|"")*"')
RE_CALL = re.compile(r"(?<![\w.])([A-Za-zА-Яа-яЁёІіЇїЄєҐґ_][\wЁёІіЇїЄєҐґ]*)\s*\(")
RE_NEW = re.compile(r"\b(?:Новый|New)\s+([A-Za-zА-Яа-яЁёІіЇїЄєҐґ_][\wЁёІіЇїЄєҐґ]*)", re.I)
RE_WORD = re.compile(r"(?<![\w.])([A-Za-zА-Яа-яЁёІіЇїЄєҐґ_][\wЁёІіЇїЄєҐґ]*)")


def global_index(rows):
    """Глобальні методи й конструктори/типи: ім'я → мінімальна версія доступності."""
    methods, types = {}, {}
    for row in rows:
        owner = lower(row.get("parent_title")) + " " + lower(row.get("parent"))
        target = None
        if row["kind"] == "methods" and ("контекст" in owner or "context" in owner):
            target = methods
        elif row["kind"] in ("ctors", "object"):
            target = types
        if target is None:
            continue
        since = ver_tuple(row.get("since", "")) or (0, 0, 0)
        for name in (row.get("name"), row.get("en")):
            if name:
                key = lower(name)
                target[key] = min(target.get(key, since), since)
    return methods, types


RE_DEF = re.compile(r"^\s*(?:Функция|Процедура|Function|Procedure)\s+([\wЁёІіЇїЄєҐґ]+)\s*\(([^)]*\)\s*(Экспорт|Export))?",
                    re.I | re.M)
_GLOBAL_DEFS: dict = {}


def config_root(path: str):
    """Найближчий предок з Configuration.xml (корінь XML-вигрузки)."""
    cur = os.path.abspath(path if os.path.isdir(path) else os.path.dirname(path))
    while True:
        if os.path.exists(os.path.join(cur, "Configuration.xml")):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            return None
        cur = parent


def global_defs(root) -> set:
    """Експортні методи глобальних загальних модулів конфігурації: їхні виклики без префікса
    йдуть у конфігурацію, а не в платформу (напр. СтрРазделить в УТ 11 у режимі 8.2.16)."""
    if not root:
        return set()
    if root not in _GLOBAL_DEFS:
        names = set()
        cm = os.path.join(root, "CommonModules")
        if os.path.isdir(cm):
            for entry in os.listdir(cm):
                if not entry.endswith(".xml"):
                    continue
                try:
                    meta = open(os.path.join(cm, entry), encoding="utf-8-sig", errors="replace").read()
                except OSError:
                    continue
                if "<Global>true</Global>" not in meta:
                    continue
                module = os.path.join(cm, entry[:-4], "Ext", "Module.bsl")
                if os.path.exists(module):
                    text = open(module, encoding="utf-8-sig", errors="replace").read()
                    names |= {lower(m.group(1)) for m in RE_DEF.finditer(text) if m.group(3)}
        _GLOBAL_DEFS[root] = names
    return _GLOBAL_DEFS[root]


def scan_path(rows, path, compat_s) -> int:
    compat = ver_tuple(compat_s)
    methods, types = global_index(rows)
    files = []
    if os.path.isdir(path):
        for dirpath, _, names in os.walk(path):
            files += [os.path.join(dirpath, n) for n in names if n.lower().endswith((".bsl", ".os"))]
    else:
        files = [path]
    hits = 0
    for file in sorted(files):
        try:
            text = open(file, encoding="utf-8-sig", errors="replace").read()
        except OSError:
            continue
        # власні методи модуля й глобальних модулів конфігурації — не виклики платформи
        own = global_defs(config_root(file)) | {lower(m.group(1)) for m in RE_DEF.finditer(text)}
        for lineno, line in enumerate(text.splitlines(), 1):
            if RE_DEF.match(line):
                continue
            code = RE_COMMENT.sub("", RE_STRING.sub('""', line))
            found = []
            for word in RE_WORD.findall(code):
                msg = LANG_ABSENT.get(lower(word))
                if msg:
                    found.append(msg)
            for name in RE_CALL.findall(code):
                if lower(name) in own:
                    continue
                since = methods.get(lower(name))
                if since and since > compat:
                    found.append(f"{name}() — с {'.'.join(map(str, since))}")
            for name in RE_NEW.findall(code):
                since = types.get(lower(name))
                if since and since > compat:
                    found.append(f"Новый {name} — с {'.'.join(map(str, since))}")
            for item in found:
                hits += 1
                print(f"{file}:{lineno}: {item}")
    print(f"\nпроверено файлов: {len(files)}, замечаний: {hits} (режим совместимости {compat_s})")
    return 1 if hits else 0


if __name__ == "__main__":
    raise SystemExit(main())
