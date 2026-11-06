#!/usr/bin/env python3
# Індекс XML-вигрузки 1С для навичок 1c-config-index / 1c-query-validate / 1c-bsl-validate.
# Python-двійник rebuild-index.ps1 (функціонально ідентичний).
#
# Один прохід по вигрузці → .cache\<id>-index.json. Індекс читають
# 1c-query-validate (імена таблиць і полів у запитах) та 1c-bsl-validate (виклики
# загальних модулів, lint по каталогу дефектів).
#
# Приклади:
#   python tools\rebuild-index.py                       # перебудувати, якщо конфігурація новіша
#   python tools\rebuild-index.py -Force                # перебудувати завжди
#   python tools\rebuild-index.py -Find "НДФЛ"          # FQN за підрядком (без перебудови)
#   python tools\rebuild-index.py -Object "Catalog.Номенклатура"
#   python tools\rebuild-index.py -ConfigPath P:\o.pudov\1С8313\src\ut -OutFile .cache\ut-index.json
#
# Відмінність від .ps1: навичка викликається як config-index.py (не .ps1 через
# -ExecutionPolicy Bypass — групова політика AllSigned), шукається спершу в
# .claude\skills\, потім у skills\.
import argparse
import datetime
import os
import subprocess
import sys
import time


def fail(msg):
    print(msg, file=sys.stderr)
    sys.exit(1)


def fmt_n(value, digits):
    # Аналог '{0:N0}' / '{0:N1}' у культурі ru-RU: групи через нерозривний пробіл, кома.
    s = f"{value:,.{digits}f}"
    return s.replace(",", "\u00a0").replace(".", ",")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("-ConfigPath", dest="ConfigPath", default="P:\\o.pudov\\1С8313\\src\\acc")
    parser.add_argument("-OutFile", dest="OutFile", default=".cache\\acc-index.json")
    parser.add_argument("-Force", dest="Force", action="store_true")
    parser.add_argument("-Find", dest="Find", default="")
    parser.add_argument("-Object", dest="Object", default="")
    args = parser.parse_args()

    # Корінь проєкту — найближчий каталог з .v8-project.json угору від цього скрипта.
    root = os.path.dirname(os.path.abspath(__file__))
    while root and not os.path.exists(os.path.join(root, ".v8-project.json")):
        parent = os.path.dirname(root)
        if parent == root:
            break
        root = parent
    if not root or not os.path.exists(os.path.join(root, ".v8-project.json")):
        fail("Не знайдено .v8-project.json — запускати з теки проєкту")

    candidates = [
        os.path.join(root, ".claude", "skills", "1c-config-index", "scripts", "config-index.py"),
        os.path.join(root, "skills", "1c-config-index", "scripts", "config-index.py"),
    ]
    script = next((c for c in candidates if os.path.exists(c)), candidates[0])
    if not os.path.exists(script):
        fail(f"Немає {script} — навичка 1c-config-index не встановлена (див. 1C-SETUP.md, розділ 1.1)")

    index_path = os.path.abspath(os.path.join(root, args.OutFile))

    # Режим запиту: індекс уже має бути на диску, нічого не перебудовується.
    if args.Find or args.Object:
        if not os.path.exists(index_path):
            fail(f"Індексу немає: {index_path} — спершу запусти без -Find/-Object")
        q = ["-IndexPath", index_path]
        if args.Find:
            q += ["-Find", args.Find]
        if args.Object:
            q += ["-Object", args.Object]
        sys.stdout.flush()
        r = subprocess.run([sys.executable, script] + q)
        sys.exit(r.returncode)

    # Перебудова: пропускаємо, якщо індекс свіжіший за Configuration.xml.
    cfg_xml = os.path.join(args.ConfigPath, "Configuration.xml")
    if not os.path.exists(cfg_xml):
        fail(f"Немає {cfg_xml} — перевір -ConfigPath")
    if not args.Force and os.path.exists(index_path):
        idx_time = os.path.getmtime(index_path)
        newest = None
        for dirpath, _dirs, files in os.walk(args.ConfigPath):
            for name in files:
                if name.lower().endswith(".xml"):
                    try:
                        t = os.path.getmtime(os.path.join(dirpath, name))
                    except OSError:
                        continue
                    if newest is None or t > newest:
                        newest = t
        if newest is not None and newest <= idx_time:
            size_kb = os.path.getsize(index_path) / 1024
            stamp = datetime.datetime.fromtimestamp(idx_time).strftime("%Y-%m-%d %H:%M")
            print(f"Індекс актуальний: {args.OutFile} ({fmt_n(size_kb, 0)} KB, {stamp})")
            print("Перебудувати примусово: -Force")
            sys.exit(0)

    out_dir = os.path.dirname(index_path)
    if not os.path.exists(out_dir):
        os.makedirs(out_dir)

    start = time.monotonic()
    sys.stdout.flush()
    r = subprocess.run([sys.executable, script, "-ConfigPath", args.ConfigPath,
                        "-OutFile", index_path, "-Detailed"])
    elapsed = time.monotonic() - start
    if r.returncode != 0:
        fail(f"config-index завершився з кодом {r.returncode}")
    size_kb = os.path.getsize(index_path) / 1024
    print(f"Готово: {args.OutFile} — {fmt_n(size_kb, 0)} KB за {fmt_n(elapsed, 1)} с")
    sys.exit(0)


if __name__ == "__main__":
    main()
