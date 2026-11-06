#!/usr/bin/env python3
"""Прогін BDD-сценаріїв (Vanessa-ADD) через vanessa-runner (`vrunner test vanessa`).

Python-двійник run-vrunner.ps1 (функціонально ідентичний).

Обгортка над `vrunner test vanessa`: підставляє шляхи проєкту, складає звіт
jUnit у tmp\\vanessa\\, друкує зведення (скільки тестів / падінь) і повертає
код виходу 1, якщо є падіння.

Потрібні: OneScript 2.2.1 (`tools\\oscript-2.2.1\\bin` проєкту у PATH),
пакети `vanessa-runner` 3.0.2 і `add` (ставляться `opm install`).
Кроки Gherkin — з бібліотек ADD (`lib\\add\\features\\libraries`).

Приклади:
  python tools\\vanessa\\run-vrunner.py -DryRun
  python tools\\vanessa\\run-vrunner.py -Base P:\\o.pudov\\Acc_copy -User "" -Tags smoke

Код виходу: 1 — помилка оточення, тайм-аут, падіння чи помилки у jUnit;
інакше код виходу vrunner.
"""
import argparse
import datetime
import os
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS_DIR = os.path.dirname(HERE)  # P:\o.pudov\1С8313\tools
OSCRIPT_BIN = os.path.join(TOOLS_DIR, "oscript-2.2.1", "bin")


class ScriptError(Exception):
    pass


def fmt_n1(value):
    # '{0:N1}' у культурі ru-RU
    return f"{value:,.1f}".replace(",", "\u00a0").replace(".", ",")


def format_list(items):
    # Аналог `[pscustomobject]... | Format-List`
    width = max(len(k) for k, _ in items)
    print()
    for k, v in items:
        if v is None:
            v = ""
        elif isinstance(v, bool):
            v = "True" if v else "False"
        print(f"{k.ljust(width)} : {v}")
    print()
    print()


def env_path(scope):
    # [Environment]::GetEnvironmentVariable('Path', 'Machine' | 'User')
    try:
        import winreg
        if scope == "Machine":
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                 r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")
        else:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment")
        with key:
            value, _ = winreg.QueryValueEx(key, "Path")
        return os.path.expandvars(value)
    except Exception:
        return ""


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    # Каталог файлової бази (або рядок з'єднання /S…)
    parser.add_argument("-Base", dest="Base", default="P:\\o.pudov\\Acc_copy")
    # Повне ім'я користувача бази; порожньо — без --db-user
    parser.add_argument("-User", dest="User", default="")
    parser.add_argument("-Password", dest="Password", default="")
    # Каталог з .feature-файлами
    parser.add_argument("-FeaturePath", dest="FeaturePath", default=os.path.join(HERE, "features"))
    # Фільтр за тегами (--tags-filter)
    parser.add_argument("-Tags", dest="Tags", default="")
    # Куди писати jUnit; типово tmp\vanessa\vrunner-<мітка часу>
    parser.add_argument("-OutputDir", dest="OutputDir", default="")
    parser.add_argument("-V8Version", dest="V8Version", default="8.3.13")
    # bddRunner.epf; порожньо — взяти ADD 6.9.5 (з українськими підписами), далі ADD, встановлений через opm
    parser.add_argument("-BddRunnerPath", dest="BddRunnerPath", default="")
    parser.add_argument("-TimeoutSec", dest="TimeoutSec", type=int, default=900)
    # Тільки показати команду
    parser.add_argument("-DryRun", dest="DryRun", action="store_true")
    args = parser.parse_args()

    oscript_bin = OSCRIPT_BIN
    vrunner = os.path.join(oscript_bin, "vrunner.bat")
    if not os.path.exists(vrunner):
        raise ScriptError(
            f"Не знайдено vrunner: {vrunner}\n"
            f"OneScript / vanessa-runner не встановлено — потрібні OneScript 2.2.1 у {oscript_bin} "
            f"і пакети vanessa-runner та add (opm install)")

    os.environ["Path"] = oscript_bin + ";" + env_path("Machine") + ";" + env_path("User")

    if not os.path.exists(args.FeaturePath):
        raise ScriptError(f"Не знайдено каталог фіч: {args.FeaturePath}")
    base = args.Base
    if base.startswith("/"):
        connection = base
    else:
        connection = "/F" + base
        if not os.path.exists(os.path.join(base, "1Cv8.1CD")):
            raise ScriptError(f"Не схоже на файлову базу (немає 1Cv8.1CD): {base}")

    bdd_runner = args.BddRunnerPath
    if not bdd_runner:
        # Спершу ADD 6.9.5 із tools\add проєкту: це робочий bddRunner, до того ж із
        # українськими підписами (див. tools\vanessa\build-bddrunner-uk.py).
        # bddRunner із пакета opm (lib\add, ADD 6.8.0) дає порожній прогін.
        candidates = [
            os.path.join(TOOLS_DIR, "add", "6.9.5", "content", "bddRunner.epf"),
            os.path.join(os.path.dirname(oscript_bin), "lib", "add", "bddRunner.epf"),
        ]
        for candidate in candidates:
            if os.path.exists(candidate):
                bdd_runner = candidate
                break
        if not bdd_runner:
            raise ScriptError(f"Не знайдено bddRunner.epf, перевірені шляхи: {'; '.join(candidates)}")

    output_dir = args.OutputDir
    if not output_dir:
        output_dir = os.path.join(HERE, "..", "..", "tmp", "vanessa",
                                  "vrunner-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    output_dir = os.path.abspath(output_dir)
    os.makedirs(output_dir, exist_ok=True)
    log_file = os.path.join(output_dir, "vrunner.log")

    # --- аргументи ----------------------------------------------------------------------
    arg_list = [
        "test", "vanessa",
        "--feature-path", '"' + os.path.abspath(args.FeaturePath) + '"',
        "--ibconnection", '"' + connection + '"',
        "--v8version", args.V8Version,
        "--workspace", '"' + os.path.abspath(os.path.join(HERE, "..", "..")) + '"',
        "--report-format", "jUnit",
        "--report-path", '"' + output_dir + '"',
    ]
    if args.User:
        arg_list += ["--db-user", '"' + args.User + '"']
    if args.Password:
        arg_list += ["--db-pwd", '"' + args.Password + '"']
    if args.Tags:
        arg_list += ["--tags-filter", '"' + args.Tags + '"']
    if bdd_runner:
        arg_list += ["--bddrunner-path", '"' + bdd_runner + '"']

    command_line = " ".join(arg_list)
    print("--- vrunner ---")
    print(command_line)

    if args.DryRun:
        format_list([("DryRun", True), ("VRunner", vrunner), ("Arguments", command_line),
                     ("OutputDir", output_dir)])
        return 0

    # --- запуск -------------------------------------------------------------------------
    start = time.monotonic()
    sys.stdout.flush()
    with open(log_file, "wb") as out, open(log_file + ".err", "wb") as err:
        proc = subprocess.Popen(f'"{vrunner}" {command_line}', stdout=out, stderr=err)
        try:
            proc.wait(timeout=args.TimeoutSec)
            timed_out = False
        except subprocess.TimeoutExpired:
            print(f"WARNING: vrunner не завершився за {args.TimeoutSec} с — зупиняю процес {proc.pid}",
                  file=sys.stderr)
            try:
                proc.kill()
            except Exception:
                pass
            timed_out = True
    elapsed = time.monotonic() - start

    junit = None
    try:
        for name in sorted(os.listdir(output_dir)):
            low = name.lower()
            if low.startswith("junit") and low.endswith(".xml") and os.path.isfile(os.path.join(output_dir, name)):
                junit = os.path.join(output_dir, name)
                break
    except OSError:
        pass

    summary = [
        ["TimedOut", timed_out],
        ["ExitCode", None if timed_out else proc.returncode],
        ["Duration", f"{fmt_n1(elapsed)} с"],
        ["OutputDir", output_dir],
        ["Log", log_file],
        ["JUnit", junit],
    ]

    failures = errors = 0
    if junit:
        try:
            root = ET.parse(junit).getroot()
            suites = root.findall("testsuite") if root.tag == "testsuites" else [root]
            if not suites:
                raise ValueError("немає testsuite")

            def num(s, attr):
                v = s.get(attr)
                return int(v) if v not in (None, "") else 0

            vals = {a: sum(num(s, a) for s in suites) for a in ("tests", "failures", "errors", "skipped")}
            failures, errors = vals["failures"], vals["errors"]
            summary += [["Tests", vals["tests"]], ["Failures", failures],
                        ["Errors", errors], ["Skipped", vals["skipped"]]]
        except Exception as e:
            print(f"WARNING: jUnit не розібрано: {e}", file=sys.stderr)

    format_list(summary)

    if timed_out:
        return 1
    if failures > 0 or errors > 0:
        return 1
    if proc.returncode != 0:
        return proc.returncode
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
