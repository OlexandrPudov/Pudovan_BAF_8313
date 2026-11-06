#!/usr/bin/env python3
"""Збирає bddRunner.epf (Vanessa-ADD) з українськими підписами.

Python-двійник build-bddrunner-uk.ps1 (функціонально ідентичний).

Обробка bddRunner від Vanessa-ADD має підписи російською та ще ~18 мовами,
але української в ній немає. Правки в бінарник не вносяться: джерела
розбираються (навичка epf-dump), у кожен блок `<v8:item>` з `ru` додається
парний `uk` зі словника `bddrunner-uk.json` (скрипт `patch-bddrunner-uk.py`),
після чого обробка збирається назад (навичка epf-build) і ставиться на місце
з резервною копією `*.orig`.

Оригінал завжди береться з `*.orig`, тому повторний запуск не накопичує правок.

Параметри:
  -AddPath    каталог із bddRunner.epf (типово ADD 6.9.5)
  -V8Path     каталог bin платформи 1С
  -Base       файлова база для розбору й збірки (потрібна, щоб не втратилися типи)
  -User       повне ім'я користувача бази
  -WorkDir    робочий каталог для джерел і результату збірки
  -Verify     після збірки розібрати готовий файл назад і порахувати мовні блоки
  -NoInstall  не ставити результат на місце (лише зібрати в WorkDir\\build)

Приклад:
  python tools\\vanessa\\build-bddrunner-uk.py -Verify

Відмінність від .ps1: навички epf-dump / epf-build викликаються як .py
(групова політика AllSigned не дає запускати непідписані .ps1).
"""
import argparse
import datetime
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


class ScriptError(Exception):
    pass


def run_py(script, args):
    sys.stdout.flush()
    return subprocess.run([sys.executable, script] + args).returncode


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("-AddPath", dest="AddPath", default=os.path.join(os.path.dirname(HERE), "add", "6.9.5", "content"))
    parser.add_argument("-V8Path", dest="V8Path", default="C:\\Program Files (x86)\\1cv8\\8.3.13.1809\\bin")
    parser.add_argument("-Base", dest="Base", default="P:\\o.pudov\\Acc_copy")
    parser.add_argument("-User", dest="User", default="")
    parser.add_argument("-WorkDir", dest="WorkDir", default=os.path.join(HERE, "..", "..", "work", "bddrunner"))
    parser.add_argument("-Verify", dest="Verify", action="store_true")
    parser.add_argument("-NoInstall", dest="NoInstall", action="store_true")
    args = parser.parse_args()

    repo_root = os.path.abspath(os.path.join(HERE, "..", ".."))
    work_dir = os.path.abspath(args.WorkDir)
    add_path = os.path.abspath(args.AddPath)

    epf_dump = os.path.join(repo_root, ".claude", "skills", "epf-dump", "scripts", "epf-dump.py")
    epf_build = os.path.join(repo_root, ".claude", "skills", "epf-build", "scripts", "epf-build.py")
    patcher = os.path.join(HERE, "patch-bddrunner-uk.py")

    for required in (epf_dump, epf_build, patcher):
        if not os.path.exists(required):
            raise ScriptError(f"Не знайдено: {required}")

    target = os.path.join(add_path, "bddRunner.epf")
    backup = target + ".orig"
    if not os.path.exists(target):
        raise ScriptError(
            f"Не знайдено bddRunner.epf: {target}\n"
            f"Vanessa-ADD не встановлено (або встановлено в інший каталог) — "
            f"поставте ADD 6.9.5 у {add_path} або вкажіть -AddPath")

    # Оригінал: *.orig, якщо вже є; інакше поточний файл стає резервною копією
    if not os.path.exists(backup):
        shutil.copy2(target, backup)
        print(f"резервна копія оригіналу: {backup}")
    original = backup

    src_dir = os.path.join(work_dir, "src")
    build_dir = os.path.join(work_dir, "build")
    built_epf = os.path.join(build_dir, "bddRunner.epf")

    os.makedirs(work_dir, exist_ok=True)

    # Платформа розбирає лише файли з відомим розширенням: копія *.orig як *.epf
    original_for_dump = os.path.join(work_dir, "bddRunner-original.epf")
    shutil.copy2(original, original_for_dump)

    if os.path.exists(src_dir):
        shutil.rmtree(src_dir)
    os.makedirs(src_dir, exist_ok=True)
    os.makedirs(build_dir, exist_ok=True)

    print("--- 1. розбір оригіналу ---")
    code = run_py(epf_dump, ["-V8Path", args.V8Path, "-InfoBasePath", args.Base, "-UserName", args.User,
                             "-InputFile", original_for_dump, "-OutputDir", src_dir, "-Format", "Hierarchical"])
    if code != 0:
        raise ScriptError(f"Розбір не вдався (код {code})")

    print("--- 2. українські підписи ---")
    code = run_py(patcher, ["--src", src_dir])
    if code != 0:
        raise ScriptError(f"Патч не вдався (код {code})")

    print("--- 3. збірка ---")
    code = run_py(epf_build, ["-V8Path", args.V8Path, "-InfoBasePath", args.Base, "-UserName", args.User,
                              "-SourceFile", os.path.join(src_dir, "bddRunner.xml"), "-OutputFile", built_epf,
                              "-Checks", "modules,handlers"])
    if code != 0:
        raise ScriptError(f"Збірка не вдалася (код {code})")
    if not os.path.exists(built_epf):
        raise ScriptError(f"Збірка не створила файл: {built_epf}")

    if args.Verify:
        print("--- 4. контрольний розбір ---")
        verify_dir = os.path.join(work_dir, "verify")
        if os.path.exists(verify_dir):
            shutil.rmtree(verify_dir)
        code = run_py(epf_dump, ["-V8Path", args.V8Path, "-InfoBasePath", args.Base, "-UserName", args.User,
                                 "-InputFile", built_epf, "-OutputDir", verify_dir, "-Format", "Hierarchical"])
        if code != 0:
            raise ScriptError(f"Контрольний розбір не вдався (код {code})")

        uk = ru = 0
        re_uk = re.compile(r"<v8:lang>uk</v8:lang>", re.IGNORECASE)
        re_ru = re.compile(r"<v8:lang>ru</v8:lang>", re.IGNORECASE)
        for dirpath, _dirs, files in os.walk(verify_dir):
            for name in files:
                if not name.lower().endswith(".xml"):
                    continue
                with open(os.path.join(dirpath, name), "r", encoding="utf-8-sig", errors="replace") as fh:
                    text = fh.read()
                uk += len(re_uk.findall(text))
                ru += len(re_ru.findall(text))
        print(f"у зібраному файлі: ru = {ru}, uk = {uk}")
        if not uk:
            raise ScriptError("У зібраному файлі немає українських підписів")

    if not args.NoInstall:
        print("--- 5. встановлення ---")
        shutil.copy2(built_epf, target)
        artifact = os.path.join(HERE, "bin", "bddRunner-uk.epf")
        os.makedirs(os.path.dirname(artifact), exist_ok=True)
        shutil.copy2(built_epf, artifact)
        print(f"поставлено: {target}")
        print(f"артефакт:   {artifact}")

    st = os.stat(built_epf)
    stamp = datetime.datetime.fromtimestamp(st.st_mtime).strftime("%d.%m.%Y %H:%M:%S")
    print()
    print(f"FullName      : {os.path.abspath(built_epf)}")
    print(f"Length        : {st.st_size}")
    print(f"LastWriteTime : {stamp}")
    print()
    print()
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    try:
        sys.exit(main())
    except ScriptError as e:
        sys.stdout.flush()
        print(str(e), file=sys.stderr)
        sys.exit(1)
