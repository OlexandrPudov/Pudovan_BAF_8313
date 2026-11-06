#!/usr/bin/env python3
"""Додає українські (`uk`) підписи до XML-джерел і модулів обробки bddRunner.

Чому саме так: bddRunner — чужа обробка Vanessa-ADD, у ній заповнені підписи
російською (`ru`) та ще ~18 мовами, але української немає. Правити бінарний EPF
не можна, тому джерела розбираються (навичка epf-dump), у кожен блок `<v8:item>`
додається парний `uk` зі словника `bddrunner-uk.json`, повідомлення `НСтр(...)`
отримують `uk = '…'`, після чого обробка збирається назад (навичка epf-build).

Що робить скрипт:

1. XML — для кожного блоку, що складається з `<v8:item>` (`<Title>`,
   `<Synonym>`, `<ToolTip>` тощо): якщо `uk` немає — додає його зі словника;
   якщо немає `ru`, а текст кириличний (у ADD трапляються блоки з помилковим
   `<v8:lang>en</v8:lang>` над російським текстом) — додає і `ru`, і `uk`.
2. BSL — у викликах `НСтр("ru = '…'; en = '…'")` додає `uk = '…'`.
3. Порожній підпис (пробіл) отримує такий самий порожній `uk`.

Скрипт працює текстовою заміною, а не через ElementTree: так зберігаються
порядок елементів, відступи й усе інше, чого парсер не переносить.

Використання:

    python tools/vanessa/patch-bddrunner-uk.py --src work/bddrunner/src
    python tools/vanessa/patch-bddrunner-uk.py --src work/bddrunner/src --check

Коди виходу: 0 — успіх (усі `ru` мають `uk`), 1 — є `ru` без перекладу
або словник не покриває джерело.
"""

import argparse
import html
import json
import os
import re
import sys

DEFAULT_MAPPING = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bddrunner-uk.json")

# Блок із самих лише <v8:item> (Title, Synonym, ToolTip…), можливо з атрибутами
BLOCK_RE = re.compile(
    r"(?P<lead>[ \t]*)<(?P<tag>[A-Za-z0-9_:]+)(?P<attrs>[^<>]*)>"
    r"(?P<body>\s*(?:<v8:item>.*?</v8:item>\s*)+)"
    r"</(?P=tag)>",
    re.S,
)

ITEM_RE = re.compile(
    r"<v8:item>\s*<v8:lang>(?P<lang>[^<]*)</v8:lang>\s*"
    r"<v8:content>(?P<content>.*?)</v8:content>\s*</v8:item>",
    re.S,
)

# НСтр("ru = '…'; en = '…'")
NSTR_RE = re.compile(r'НСтр\(\s*"(?P<body>(?:[^"]|"")*)"', re.S)
NSTR_PAIR_RE = re.compile(r"(?P<lang>[A-Za-z]{2})\s*=\s*'(?P<text>(?:[^']|'')*)'")

CYRILLIC_RE = re.compile(r"[А-Яа-яЁёІіЇїЄєҐґ]")

ITEM_TEMPLATE = (
    "{indent}<v8:item>\n"
    "{indent}\t<v8:lang>{lang}</v8:lang>\n"
    "{indent}\t<v8:content>{content}</v8:content>\n"
    "{indent}</v8:item>\n"
)


def escape(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def translate(mapping, source):
    """Переклад за точним текстом; для порожнього підпису — той самий пробіл."""
    if source in mapping:
        return mapping[source]
    if source.strip() and source.strip() in mapping:
        return mapping[source.strip()]
    if not source.strip():
        return source
    return None


def patch_xml(text, mapping, path, stats, missing):
    def repl(match):
        body = match.group("body")
        items = list(ITEM_RE.finditer(body))
        if not items:
            return match.group(0)

        indent = body[: items[0].start()].rsplit("\n", 1)[-1] or (match.group("lead") + "\t")
        parsed = [
            (
                (item.group("lang") or "").strip(),
                item.group("content"),
                html.unescape(item.group("content")),
            )
            for item in items
        ]
        langs = [lang for lang, _raw, _text in parsed]
        ru = next((text for lang, _raw, text in parsed if lang == "ru"), None)
        source = ru if ru is not None else parsed[0][2]

        added = []

        # Блок без ru, але з кириличним текстом під чужим кодом мови
        if ru is None:
            if not CYRILLIC_RE.search(source):
                missing.append((path, f"{match.group('tag')}: немає ru, текст {source!r}"))
                return match.group(0)
            added.append(("ru", source))
            stats["ru_added"] += 1
            ru = source

        if "uk" not in langs:
            uk = translate(mapping, ru)
            if uk is None:
                missing.append((path, f"{match.group('tag')}: {ru!r}"))
                return match.group(0)
            added.append(("uk", uk))
            stats["uk_added"] += 1
        else:
            stats["uk_present"] += 1

        if not added:
            return match.group(0)

        # ru — перед першим елементом, uk — після ru (або в кінці)
        rendered = "".join(
            ITEM_TEMPLATE.format(indent=indent, lang=lang, content=escape(content))
            for lang, content in added
            if lang == "ru"
        )
        rendered += "".join(
            ITEM_TEMPLATE.format(indent=indent, lang=lang, content=raw)
            for lang, raw, _text in parsed
        )
        rendered += "".join(
            ITEM_TEMPLATE.format(indent=indent, lang=lang, content=escape(content))
            for lang, content in added
            if lang == "uk"
        )
        tail = body[items[-1].end():].rsplit("\n", 1)[-1]
        new_body = "\n" + rendered + tail
        return (
            f"{match.group('lead')}<{match.group('tag')}{match.group('attrs')}>"
            f"{new_body}</{match.group('tag')}>"
        )

    return BLOCK_RE.sub(repl, text)


def patch_bsl(text, mapping, path, stats, missing):
    def repl(match):
        body = match.group("body")
        pairs = list(NSTR_PAIR_RE.finditer(body))
        langs = {pair.group("lang") for pair in pairs}
        if "ru" not in langs or "uk" in langs:
            return match.group(0)
        ru_pair = next(pair for pair in pairs if pair.group("lang") == "ru")
        ru_text = ru_pair.group("text").replace("''", "'")
        uk = translate(mapping, ru_text)
        if uk is None:
            missing.append((path, f"НСтр: {ru_text!r}"))
            return match.group(0)
        uk_escaped = uk.replace('"', '""').replace("'", "''")
        stats["nstr_added"] += 1
        return f'НСтр("{body}; uk = \'{uk_escaped}\'"'

    return NSTR_RE.sub(repl, text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="каталог джерел обробки (той, що містить bddRunner.xml)")
    ap.add_argument("--mapping", default=DEFAULT_MAPPING)
    ap.add_argument("--check", action="store_true", help="лише перевірити, нічого не писати")
    args = ap.parse_args()

    with open(args.mapping, encoding="utf-8") as f:
        mapping = json.load(f)

    if not os.path.isdir(args.src):
        print(f"немає каталогу джерел: {args.src}", file=sys.stderr)
        return 1

    stats = {"xml": 0, "xml_changed": 0, "bsl": 0, "bsl_changed": 0,
             "uk_added": 0, "ru_added": 0, "nstr_added": 0, "uk_present": 0}
    missing = []

    for root, _dirs, files in os.walk(args.src):
        for name in sorted(files):
            path = os.path.join(root, name)
            if name.endswith(".xml"):
                stats["xml"] += 1
                patch = patch_xml
                counter = "xml_changed"
            elif name.endswith(".bsl"):
                stats["bsl"] += 1
                patch = patch_bsl
                counter = "bsl_changed"
            else:
                continue
            with open(path, encoding="utf-8", newline="") as f:
                text = f.read()
            new_text = patch(text, mapping, path, stats, missing)
            if new_text == text:
                continue
            stats[counter] += 1
            if not args.check:
                with open(path, "w", encoding="utf-8", newline="") as f:
                    f.write(new_text)

    print(f"XML: {stats['xml']} (змінено {stats['xml_changed']}), "
          f"BSL: {stats['bsl']} (змінено {stats['bsl_changed']})")
    print(f"додано uk у підписи: {stats['uk_added']}, додано ru: {stats['ru_added']}, "
          f"НСтр з uk: {stats['nstr_added']}, uk уже був: {stats['uk_present']}")

    if missing:
        print(f"без перекладу: {len(missing)}", file=sys.stderr)
        for path, src in missing[:50]:
            print(f"  {os.path.relpath(path, args.src)}: {src}", file=sys.stderr)
        return 1

    if args.check:
        changed = stats["xml_changed"] + stats["bsl_changed"]
        return 0 if changed == 0 else 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
