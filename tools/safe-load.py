# -*- coding: utf-8 -*-
"""Безпечне часткове завантаження в базу: вивантажити -> порівняти -> завантажити -> запам'ятати.

Правки, зроблені користувачем у Конфігураторі, не затираються: якщо файл у базі відрізняється
від стану після попереднього завантаження (еталона), завантаження не виконується.

  python tools\\safe-load.py check -Server "сервер\\база" -List tmp\\files.txt
  python tools\\safe-load.py load  -Server "сервер\\база" -List tmp\\files.txt

  -List    файл UTF-8: шляхи відносно src (Documents/X.xml, Documents/X/Forms/Ф.xml, ...)
  -Src     каталог вигрузки (типово src\\ut)
  -Merged  шляхи через кому: правки користувача вже перенесено в src
  -New     шляхи через кому: форми, макети, команди, яких у базі ще немає
  -LiveDir готова вигрузка замість бази (лише для check, для тестів)

Коди: 0 - гаразд, 1 - помилка, 3 - у базі є правки, яких немає в src (нічого не завантажено).
"""
import argparse
import difflib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
V8 = Path(r"C:\Program Files (x86)\1cv8\8.3.13.1809\bin\1cv8.exe")
TYPES = {
    "Documents": "Document", "CommonModules": "CommonModule", "CommonForms": "CommonForm",
    "CommonCommands": "CommonCommand", "CommonTemplates": "CommonTemplate", "Catalogs": "Catalog",
    "InformationRegisters": "InformationRegister", "AccumulationRegisters": "AccumulationRegister",
    "Roles": "Role", "Reports": "Report", "DataProcessors": "DataProcessor", "Enums": "Enum",
    "Constants": "Constant", "ScheduledJobs": "ScheduledJob", "DocumentJournals": "DocumentJournal",
    "EventSubscriptions": "EventSubscription", "SessionParameters": "SessionParameter",
}


def stem(name):
    return re.sub(r"\.(xml|bsl)$", "", name)


def object_name(rel):
    """Шлях файлу -> ім'я для -listFile вивантаження."""
    parts = rel.split("/")
    if parts[0] == "Subsystems":
        path = rel.split("/Ext/")[0].split("/")
        return ".".join("Subsystem." + stem(p) for p in path if p != "Subsystems")
    if parts[0] not in TYPES:
        raise SystemExit("Невідомий вид об'єкта: " + rel)
    name = "%s.%s" % (TYPES[parts[0]], stem(parts[1]))
    if len(parts) > 3 and parts[2] in ("Forms", "Templates"):
        name += ".%s.%s" % (parts[2][:-1], stem(parts[3]))
    return name


def norm(path):
    data = path.read_bytes()
    try:
        text = data.decode("utf-8-sig")
        if path.suffix == ".xml":  # платформа коментарі XML не зберігає
            text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
        return [s.strip() for s in text.splitlines() if s.strip()]
    except UnicodeDecodeError:
        return [data.hex()]


def designer(server, args, log):
    cmd = '"%s" DESIGNER /S "%s" /WA+ %s /Out "%s" /DisableStartupDialogs' % (V8, server, args, log)
    code = subprocess.run(cmd).returncode
    if code:
        text = log.read_bytes().decode("cp1251", "replace").strip() if log.exists() else ""
        print("Конфігуратор: код %s\n%s" % (code, text))
    return code


def dump(server, objects, target, work):
    lst = work / "objects.txt"
    lst.write_text("\n".join(objects), encoding="utf-8")
    return designer(server, '/DumpConfigToFiles "%s" -listFile "%s" -Format Hierarchical'
                    % (target, lst), work / "dump.log")


def affected(live, rel):
    """Файли вигрузки, які перезапише завантаження rel (форма - разом із модулем)."""
    base = rel[:-4] if rel.endswith(".xml") else None
    out = []
    for path in live.rglob("*"):
        if path.is_file():
            item = path.relative_to(live).as_posix()
            if item == rel or (base and item.startswith(base + "/")):
                out.append(item)
    return out


def save_base(live, base):
    for path in live.rglob("*"):
        if path.is_file():
            dst = base / path.relative_to(live)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, dst)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("check", "load"))
    ap.add_argument("-Server", required=True)
    ap.add_argument("-List", required=True)
    ap.add_argument("-Src", default=str(ROOT / "src" / "ut"))
    ap.add_argument("-Merged", default="")
    ap.add_argument("-New", default="")
    ap.add_argument("-LiveDir")
    ap.add_argument("-BaseDir")
    a = ap.parse_args()
    if a.LiveDir and a.mode == "load":
        raise SystemExit("-LiveDir лише для check")

    def split(value):
        return {s.strip().replace("\\", "/") for s in value.split(",") if s.strip()}

    src = Path(a.Src).resolve()
    base = Path(a.BaseDir) if a.BaseDir else ROOT / ".cache" / "live-base" / re.sub(r"\W+", "_", a.Server)
    lines = Path(a.List).read_text(encoding="utf-8-sig").splitlines()
    files = [s.strip().replace("\\", "/") for s in lines if s.strip()]
    merged, new = split(a.Merged), split(a.New)
    missing = [f for f in files if not (src / f).exists()]
    if missing or not files:
        raise SystemExit("Немає файлів у src: " + (", ".join(missing) or "список порожній"))

    work = Path(tempfile.mkdtemp(prefix="load-", dir=str(ROOT / "tmp")))
    live = Path(a.LiveDir).resolve() if a.LiveDir else work / "live"
    objects = sorted({object_name(f) for f in files if f not in new})
    if not a.LiveDir and objects:
        live.mkdir()
        if dump(a.Server, objects, live, work):
            print("Базу не звірено, нічого не завантажено.")
            return 1

    foreign = []
    checked = set()
    for f in files:
        if f in new:
            continue
        found = affected(live, f)
        if f not in found:
            print("Немає у вигрузці бази: %s (новий - вказати в -New)" % f)
            return 1
        checked.update(found)
    for item in sorted(checked):
        now = norm(live / item)
        ours = norm(src / item) if (src / item).exists() else []
        known = norm(base / item) if (base / item).exists() else None
        # порядок рядків важливий (перестановка елементів форми - теж правка), крім прав ролі:
        # їх платформа впорядковує сама
        same_rights = item.endswith("/Rights.xml") and sorted(now) in (sorted(ours), sorted(known or []))
        if now == ours or now == known or same_rights or item in merged:
            continue
        foreign.append(item)
        print("\nПРАВКИ В БАЗІ: %s%s" % (item, "" if known else " (еталона ще немає)"))
        diff = list(difflib.unified_diff(known or ours, now, "було", "у базі", lineterm="", n=0))
        print("\n".join(diff[2:42]))
        if len(diff) > 42:
            print("... ще рядків: %d" % (len(diff) - 42))
    print("\nЗвірено файлів: %d, з чужими правками: %d. Вигрузка: %s" % (len(checked), len(foreign), live))
    if foreign:
        print("Нічого не завантажено. Перенести правки в src і повторити з -Merged.")
        return 3
    if a.mode == "check":
        if not a.LiveDir:  # база збігається з src - це й є еталон для наступного завантаження
            for item in checked:
                if (src / item).exists() and norm(live / item) == norm(src / item):
                    dst = base / item
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(live / item, dst)
        return 0

    lst = work / "files.txt"
    lst.write_text("\n".join(files), encoding="utf-8")
    if designer(a.Server, '/LoadConfigFromFiles "%s" -listFile "%s" -Format Hierarchical -partial /UpdateDBCfg'
                % (src, lst), work / "load.log"):
        return 1
    after = work / "after"
    after.mkdir()
    if dump(a.Server, sorted({object_name(f) for f in files}), after, work):
        print("Завантажено, але контрольне вивантаження не вдалося: еталон не оновлено.")
        return 1
    save_base(after, base)
    print("Завантажено, еталон оновлено: %s" % base)
    return 0


if __name__ == "__main__":
    sys.exit(main())
