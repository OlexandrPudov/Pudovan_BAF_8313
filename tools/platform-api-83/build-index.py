"""Сборка офлайн-индекса Синтакс-Помощника 8.3 из распакованного .hbk.

Вход: tmp/hbk-html (objects/, tables/)
Выход: tools/platform-api-83/index.json (компактный) + tools/platform-api-83/text.jsonl (полные тексты)
"""

import html as html_module
import json
import os
import re
import sys
from multiprocessing import Pool

HTML_ROOT = os.path.join("tmp", "hbk-html")
OUT_DIR = os.path.dirname(os.path.abspath(__file__))  # незалежно від поточного каталогу

RE_TITLE = re.compile(r'<h1 class="V8SH_pagetitle">(.*?)</h1>', re.S)
# Довідка 8.3.13 пише <div class="V8SH_…">, новіші — <p class="V8SH_…">; приймаємо обидва.
RE_PARENT = re.compile(r'<(?:p|div) class="V8SH_title">(.*?)</(?:p|div)>', re.S)
RE_HEADING = re.compile(r'<(?:p|div) class="V8SH_heading">(.*?)</(?:p|div)>', re.S)
RE_SINCE = re.compile(r'<(?:p|div) class="V8SH_versionInfo">(.*?)</(?:p|div)>', re.S)
RE_CHAPTER = re.compile(r'<(?:p|div) class="V8SH_chapter">(.*?)</(?:p|div)>', re.S)
RE_LINK = re.compile(r'<a [^>]*href="v8help://[^"]*"[^>]*>(.*?)</a>', re.S)
RE_TAG = re.compile(r"<[^>]+>")
RE_WS = re.compile(r"[ \t\r\f\v]+")

KIND_DIRS = ("methods", "properties", "events", "ctors", "fields", "params", "formparams")
EN_RE = re.compile(r"^(.*?)\s*\(([^()]*)\)$")


def clean(fragment):
    if not fragment:
        return ""
    text = RE_LINK.sub(r"\1", fragment)
    text = RE_TAG.sub(" ", text)
    text = html_module.unescape(text)
    text = text.replace("\xa0", " ")
    text = RE_WS.sub(" ", text)
    return text.strip()


def split_name(title):
    """'СтрШаблон (StrTemplate)' -> ('СтрШаблон', 'StrTemplate')."""
    match = EN_RE.match(title.strip())
    if match:
        return match.group(1).strip(), match.group(2).strip()
    return title.strip(), ""


def parse_page(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            raw = handle.read()
    except OSError:
        return None

    title = clean(RE_TITLE.search(raw).group(1)) if RE_TITLE.search(raw) else ""
    if not title:
        return None

    parent = clean(RE_PARENT.search(raw).group(1)) if RE_PARENT.search(raw) else ""
    heading = clean(RE_HEADING.search(raw).group(1)) if RE_HEADING.search(raw) else ""
    since = clean(RE_SINCE.search(raw).group(1)) if RE_SINCE.search(raw) else ""

    # разбиваем тело на главы: Синтаксис / Параметры / Описание / Возвращаемое значение / Доступность
    chapters = {}
    matches = list(RE_CHAPTER.finditer(raw))
    for index, match in enumerate(matches):
        name = clean(match.group(1)).rstrip(":").strip().lower()
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(raw)
        body = raw[start:end]
        chapters[name] = clean(body)

    syntax = ""
    for key in ("синтаксис",):
        if key in chapters:
            syntax = chapters[key]
            break
    description = chapters.get("описание", "")
    availability = chapters.get("доступность", "")
    returns = chapters.get("возвращаемое значение", "")

    rel = os.path.relpath(path, HTML_ROOT).replace("\\", "/")
    parts = rel.split("/")

    kind = "object"
    owner_parts = []
    for index in range(len(parts) - 1, 0, -1):
        if parts[index] in KIND_DIRS:
            kind = parts[index]
            owner_parts = parts[:index]
            break
    if kind == "object" and parts[0] == "tables":
        kind = "table"

    # ближайший человеческий сегмент пути перед каталогом вида
    ID_RE = re.compile(r"^(object|catalog|table|form|def|catalogs|methods)\d+$", re.I)
    parent_object = ""
    for segment in reversed(owner_parts[1:] if owner_parts else []):
        if not ID_RE.match(segment):
            parent_object = segment
            break

    name_ru, name_en = split_name(heading or title)
    parent_title = split_name(parent)[0] if parent else ""

    return {
        "id": rel,
        "title": title,
        "name": name_ru,
        "en": name_en,
        "kind": kind,
        "parent": parent_object or parent_title,
        "parent_title": parent_title,
        "syntax": syntax[:600],
        "since": since,
        "availability": availability[:300],
        "returns": returns[:400],
        "description": description[:1200],
    }


def main():
    paths = []
    for root, _dirs, files in os.walk(os.path.join(HTML_ROOT, "objects")):
        for filename in files:
            if filename.endswith(".html"):
                paths.append(os.path.join(root, filename))
    table_root = os.path.join(HTML_ROOT, "tables")
    if os.path.isdir(table_root):
        for root, _dirs, files in os.walk(table_root):
            for filename in files:
                if filename.endswith(".html"):
                    paths.append(os.path.join(root, filename))

    print("файлов к разбору:", len(paths))
    with Pool() as pool:
        rows = [row for row in pool.imap_unordered(parse_page, paths, chunksize=200) if row]

    rows.sort(key=lambda row: (row["kind"], row["name"]))
    os.makedirs(OUT_DIR, exist_ok=True)

    with open(os.path.join(OUT_DIR, "index.json"), "w", encoding="utf-8") as handle:
        json.dump(rows, handle, ensure_ascii=False, separators=(",", ":"))

    with open(os.path.join(OUT_DIR, "text.jsonl"), "w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    kinds = {}
    for row in rows:
        kinds[row["kind"]] = kinds.get(row["kind"], 0) + 1
    print("записей:", len(rows))
    print("по видам:", kinds)
    size = os.path.getsize(os.path.join(OUT_DIR, "index.json")) / 1024 / 1024
    print(f"index.json: {size:.1f} MB")


if __name__ == "__main__":
    main()
