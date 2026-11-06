#!/usr/bin/env python3
"""Перемикає типову версію формату XML-вигрузки й режим сумісності в генераторах навичок.

Навички визначають версію формату з наявної вигрузки (корінь Configuration.xml).
Значення нижче — лише ЗАПАСНЕ (fallback), коли вигрузки поруч немає (нова обробка,
новий скаффолд). Для платформи 8.3.13 воно мусить збігатися з тим, що пише сама
платформа, інакше 8.3.13 відкине файл («Неизвестная версия формата»).

Поточні значення зберігаються в .v8-project.json (ключі formatVersion,
compatibilityMode). Скрипт ідемпотентний: замінює поточне → нове.

    python tools/set-format-version.py --format 2.7 --compat Version8_2_13
    python tools/set-format-version.py --detect P:\\o.pudov\\1С8313\\src\\acc   # взяти з вигрузки
    python tools/set-format-version.py --show
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = os.path.join(ROOT, ".opencode", "skills")
PROJECT = os.path.join(ROOT, ".v8-project.json")

# Файли-обгортки з жорстко вписаним version="…" у шаблонах XML
TEMPLATE_FILES = [
    "role-expert/scripts/role-compile.ps1",
    "subsystem-expert/scripts/interface-edit.ps1",
    "subsystem-expert/scripts/subsystem-compile.ps1",
    "mxl-expert/scripts/add-template.ps1",
    "epf-expert/scripts/add-form.ps1",
    "epf-expert/scripts/epf-init.ps1",
    "erf-expert/scripts/erf-init.ps1",
    "epf-help-template/scripts/add-help-template.ps1",
]


def read_text(path):
    with open(path, "rb") as fh:
        raw = fh.read()
    bom = raw.startswith(b"\xef\xbb\xbf")
    return raw[3:].decode("utf-8") if bom else raw.decode("utf-8"), bom


def write_text(path, text, bom):
    data = text.encode("utf-8")
    with open(path, "wb") as fh:
        fh.write((b"\xef\xbb\xbf" if bom else b"") + data)


def load_project():
    text, _ = read_text(PROJECT)
    return json.loads(text)


def save_project(cfg):
    _, bom = read_text(PROJECT)
    write_text(PROJECT, json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", bom)


def patterns(old_fv, new_fv, old_cm, new_cm):
    o, n = re.escape(old_fv), new_fv
    oc = re.escape(old_cm)
    return [
        # --- формат: запасні значення в функціях визначення версії
        (rf'(\breturn\s+)(["\']){o}\2', rf'\g<1>\g<2>{n}\g<2>'),
        (rf'(\bor\s+)(["\']){o}\2', rf'\g<1>\g<2>{n}\g<2>'),
        (rf"(dest='FormatVersion',\s*default=')({o})'", rf"\g<1>{n}'"),
        (rf'(\[string\]\$FormatVersion\s*=\s*"){o}"', rf'\g<1>{n}"'),
        (rf'(\$(?:script:)?formatVersion\s*=\s*"){o}"', rf'\g<1>{n}"'),
        (rf'(\bformat_version\s*=\s*"){o}"', rf'\g<1>{n}"'),
        (rf'(else\s*\{{\s*"){o}("\s*\}})', rf'\g<1>{n}\g<2>'),
        (rf'(Get-FormatRank\s+"){o}"', rf'\g<1>{n}"'),
        (rf'(format_rank\(")({o})"\)', rf'\g<1>{n}")'),
        (rf'(\belse\s+")({o})"', rf'\g<1>{n}"'),
        # --- режим сумісності: типові значення генераторів
        (rf"(dest='CompatibilityMode',\s*default=')({oc})'", rf"\g<1>{new_cm}'"),
        (rf'(\[string\]\$CompatibilityMode\s*=\s*"){oc}"', rf'\g<1>{new_cm}"'),
        (rf'(\breturn\s+"){oc}"', rf'\g<1>{new_cm}"'),
        (rf'(COMPAT_BY_FORMAT\.get\(format_version,\s*"){oc}"', rf'\g<1>{new_cm}"'),
        (rf'(else\s*\{{\s*"){oc}("\s*\}})', rf'\g<1>{new_cm}\g<2>'),
    ]


def apply(old_fv, new_fv, old_cm, new_cm, dry=False):
    pats = [(re.compile(p), r) for p, r in patterns(old_fv, new_fv, old_cm, new_cm)]
    tpl = re.compile(rf'(\bversion="){re.escape(old_fv)}"')
    changed = {}
    for dirpath, _, files in os.walk(SKILLS):
        for name in files:
            if not name.endswith((".py", ".ps1")):
                continue
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, SKILLS).replace(os.sep, "/")
            if rel.startswith(("form-validate/", "validate/scripts/form-validate")):
                continue  # там пороги «властивість з’явилась у версії N», не типові значення
            text, bom = read_text(path)
            new = text
            count = 0
            for rx, rep in pats:
                new, k = rx.subn(rep, new)
                count += k
            if rel in TEMPLATE_FILES:
                new, k = tpl.subn(rf'\g<1>{new_fv}"', new)
                count += k
            if count:
                changed[rel] = count
                if not dry:
                    write_text(path, new, bom)
    return changed


def detect(src_dir):
    cfg = os.path.join(src_dir, "Configuration.xml")
    if not os.path.exists(cfg):
        sys.exit(f"немає {cfg} — спершу вивантажте конфігурацію в XML")
    text, _ = read_text(cfg)
    fv = re.search(r'<MetaDataObject[^>]*\bversion="([^"]+)"', text)
    cm = re.search(r"<CompatibilityMode>([^<]+)</CompatibilityMode>", text)
    app = re.search(r"<DefaultRunMode>([^<]+)</DefaultRunMode>", text)
    return (fv.group(1) if fv else None, cm.group(1) if cm else None, app.group(1) if app else None)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--format", help="нова типова версія формату, напр. 2.7")
    ap.add_argument("--compat", help="новий типовий режим сумісності, напр. Version8_2_13")
    ap.add_argument("--detect", help="каталог вигрузки: взяти версію формату й режим із Configuration.xml")
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    cfg = load_project()
    cur_fv = cfg.get("formatVersion", "2.17")
    cur_cm = cfg.get("compatibilityMode", "Version8_3_24")

    if args.show:
        print(f"formatVersion={cur_fv} compatibilityMode={cur_cm}")
        return 0

    new_fv, new_cm = args.format, args.compat
    if args.detect:
        fv, cm, run = detect(args.detect)
        print(f"вигрузка: формат {fv}, режим сумісності {cm}, основний режим запуску {run}")
        new_fv = new_fv or fv
        new_cm = new_cm or cm
    new_fv = new_fv or cur_fv
    new_cm = new_cm or cur_cm

    if (new_fv, new_cm) == (cur_fv, cur_cm):
        print("без змін")
        return 0

    changed = apply(cur_fv, new_fv, cur_cm, new_cm, args.dry_run)
    for rel, k in sorted(changed.items()):
        print(f"  {k:3}  {rel}")
    print(f"файлів: {len(changed)}, замін: {sum(changed.values())}  ({cur_fv}/{cur_cm} → {new_fv}/{new_cm})")
    if not args.dry_run:
        cfg["formatVersion"] = new_fv
        cfg["compatibilityMode"] = new_cm
        save_project(cfg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
