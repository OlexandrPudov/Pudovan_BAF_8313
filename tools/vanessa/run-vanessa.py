#!/usr/bin/env python3
"""Запуск Vanessa-Automation проти бази 1С у пакетному режимі.

Python-двійник run-vanessa.ps1 (функціонально ідентичний).

Формує VAParams.json, збирає командний рядок платформи за офіційним
синтаксисом VA (`/C"StartFeaturePlayer;VAParams=<файл>"`) і повертає
зведення: код виходу, шляхи логу, jUnit-звіту та Allure.

Працює без vanessa-runner і без хаба OneScript — потрібні лише
vanessa-automation-single.epf, платформа 1С і файлова база.

Приклади:
  python tools\\vanessa\\run-vanessa.py -Base P:\\o.pudov\\Acc_copy -User "" -DryRun
  python tools\\vanessa\\run-vanessa.py -Base P:\\o.pudov\\Acc_copy -User "" -Tags smoke

Код виходу: 1 — помилка параметрів/оточення або є падіння у jUnit; інакше 0.
"""
import argparse
import datetime
import json
import os
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))


class ScriptError(Exception):
    pass


def ensure_dir(path):
    if not os.path.exists(path):
        os.makedirs(path, exist_ok=True)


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


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    # Шлях до файлової бази (каталог з 1Cv8.1CD)
    parser.add_argument("-Base", dest="Base", required=True)
    # Повне ім'я користувача, як у списку користувачів бази; порожньо — без /N
    parser.add_argument("-User", dest="User", default="")
    parser.add_argument("-Password", dest="Password", default="")
    # Каталог з .feature-файлами
    parser.add_argument("-FeaturePath", dest="FeaturePath", default=os.path.join(HERE, "features"))
    # Куди складати лог, jUnit і Allure; типово tmp\vanessa\<мітка часу>
    parser.add_argument("-OutputDir", dest="OutputDir", default="")
    # Повний шлях до vanessa-automation-single.epf
    parser.add_argument("-VaPath", dest="VaPath",
                        default=os.path.join(os.path.dirname(HERE), "vanessa-automation", "vanessa-automation-single.epf"))
    # Готовий VAParams.json (тоді -FeaturePath/-Tags ігноруються)
    parser.add_argument("-ParamsFile", dest="ParamsFile", default="")
    # Фільтр за тегами, через кому
    parser.add_argument("-Tags", dest="Tags", default="")
    # Який клієнт запускати: 1cv8.exe (товстий) або 1cv8c.exe (тонкий)
    parser.add_argument("-Client", dest="Client", default="1cv8.exe")
    # Каталог bin платформи 1С
    parser.add_argument("-PlatformBin", dest="PlatformBin", default="C:\\Program Files (x86)\\1cv8\\8.3.13.1809\\bin")
    # Бібліотеки кроків (features\libraries) з пакета ADD
    parser.add_argument("-LibrariesPath", dest="LibrariesPath", default=os.path.join(os.path.dirname(HERE), "add", "6.9.5", "content", "features", "libraries"))
    parser.add_argument("-TimeoutSec", dest="TimeoutSec", type=int, default=900)
    # Показати командний рядок і шляхи, нічого не запускаючи
    parser.add_argument("-DryRun", dest="DryRun", action="store_true")
    args = parser.parse_args()

    if not os.path.exists(args.VaPath):
        raise ScriptError(
            f"Не знайдено Vanessa-Automation: {args.VaPath}\n"
            f"Vanessa-Automation не встановлено — покладіть vanessa-automation-single.epf "
            f"за цим шляхом або вкажіть -VaPath")
    params_file = args.ParamsFile
    if not params_file and not os.path.exists(args.FeaturePath):
        raise ScriptError(f"Не знайдено каталог фіч: {args.FeaturePath}")

    output_dir = args.OutputDir
    if not output_dir:
        output_dir = os.path.join(HERE, "..", "..", "tmp", "vanessa",
                                  datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    output_dir = os.path.abspath(output_dir)
    ensure_dir(output_dir)
    junit_dir = os.path.join(output_dir, "junit")
    allure_dir = os.path.join(output_dir, "allure")
    ensure_dir(junit_dir)
    ensure_dir(allure_dir)

    # --- VAParams.json ------------------------------------------------------------------
    if not params_file:
        project_root = os.path.abspath(os.path.join(HERE, "..", ".."))
        va_params = {
            "КаталогПроекта": project_root,
            "КаталогФич": os.path.abspath(args.FeaturePath),
            "КаталогиБиблиотек": [args.LibrariesPath],
            "ЗагрузитьСценарии": False,
            "ВыполнитьСценарии": True,
            "ЗавершитьРаботуСистемы": True,
            "ЗакрытьTestClientПослеЗапускаСценариев": True,
            "ОстановкаПриВозникновенииОшибки": False,
            "ДелатьЛогВыполненияСценариевВТекстовыйФайл": True,
            "ИмяФайлаЛогВыполненияСценариев": os.path.join(output_dir, "scenarios.log"),
            "ДелатьОтчетВФорматеjUnit": True,
            "КаталогOutputjUnit": junit_dir,
            "ДелатьОтчетВФорматеАллюр": True,
            "КаталогOutputAllureБазовый": allure_dir,
            "СоздаватьПодкаталогВКаталогеAllureДляЭтойСборки": True,
            "ВыгружатьСтатусВыполненияСценариевВФайл": True,
            "ПутьКФайлуДляВыгрузкиСтатусаВыполненияСценариев": os.path.join(output_dir, "status.log"),
            "СписокТеговИсключение": ["Ignore", "Video"],
            "КоличествоСекундПоискаОкна": "15",
            "StartFeaturePlayer": False,
        }
        if args.Tags:
            va_params["СписокТеговОтбор"] = [t.strip() for t in args.Tags.split(",") if t.strip()]
        params_file = os.path.join(output_dir, "VAParams.json")
        with open(params_file, "w", encoding="utf-8", newline="") as fh:
            fh.write(json.dumps(va_params, ensure_ascii=False, indent=4))

    # --- командний рядок ----------------------------------------------------------------
    client_path = os.path.join(args.PlatformBin, args.Client)
    if not os.path.exists(client_path):
        raise ScriptError(f"Не знайдено клієнт: {client_path}")

    is_file_base = os.path.exists(os.path.join(args.Base, "1Cv8.1CD"))
    connect_arg = f'/F"{args.Base}"' if is_file_base else args.Base

    va_args = ["ENTERPRISE", connect_arg]
    if args.User:
        va_args.append(f'/N"{args.User}"')
    if args.Password:
        va_args.append(f'/P"{args.Password}"')
    va_args += [
        "/DisableStartupDialogs",
        "/Execute",
        f'"{args.VaPath}"',
        "/C",
        f'"StartFeaturePlayer;QuietInstallVanessaExt;VAParams={params_file}"',
        "/Out",
        f'"{os.path.join(output_dir, "platform-out.txt")}"',
    ]
    arg_string = " ".join(va_args)

    print("--- команда ---")
    print(f'"{client_path}" {arg_string}')

    if args.DryRun:
        format_list([("DryRun", True), ("Client", client_path), ("Arguments", arg_string),
                     ("Params", params_file), ("OutputDir", output_dir)])
        return 0

    # --- запуск -------------------------------------------------------------------------
    start = time.monotonic()
    # Один рядок аргументів: ім'я користувача з пробілом не розсипається
    sys.stdout.flush()
    proc = subprocess.Popen(f'"{client_path}" {arg_string}')
    try:
        proc.wait(timeout=args.TimeoutSec)
        timed_out = False
    except subprocess.TimeoutExpired:
        print(f"WARNING: VA не завершилась за {args.TimeoutSec} с — зупиняю процес {proc.pid}", file=sys.stderr)
        try:
            proc.kill()
        except Exception:
            pass
        timed_out = True
    elapsed = time.monotonic() - start

    junit_file = None
    for dirpath, _dirs, files in os.walk(junit_dir):
        for name in sorted(files):
            if name.lower().endswith(".xml"):
                junit_file = os.path.join(dirpath, name)
                break
        if junit_file:
            break
    status_file = os.path.join(output_dir, "status.log")
    log_file = os.path.join(output_dir, "scenarios.log")

    status = None
    if os.path.exists(status_file):
        with open(status_file, "r", encoding="utf-8-sig", errors="replace") as fh:
            status = fh.read().strip()

    summary = [
        ["TimedOut", timed_out],
        ["ExitCode", None if timed_out else proc.returncode],
        ["Duration", f"{fmt_n1(elapsed)} с"],
        ["OutputDir", output_dir],
        ["Params", params_file],
        ["Log", log_file if os.path.exists(log_file) else None],
        ["Status", status],
        ["JUnit", junit_file],
        ["Allure", allure_dir if os.path.exists(allure_dir) else None],
    ]

    # --- витяг підсумку з jUnit ---------------------------------------------------------
    failures = 0
    if junit_file:
        try:
            root = ET.parse(junit_file).getroot()
            suite = root.find("testsuite") if root.tag == "testsuites" else root
            if suite is None:
                raise ValueError("немає testsuite")

            def num(attr):
                v = suite.get(attr)
                return int(v) if v not in (None, "") else 0

            failures = num("failures")
            summary += [["Tests", num("tests")], ["Failures", failures],
                        ["Errors", num("errors")], ["Skipped", num("skipped")]]
        except Exception as e:
            print(f"WARNING: jUnit не розібрано: {e}", file=sys.stderr)

    # VAParams.json навмисно лишається в OutputDir — це протокол налаштувань прогону
    format_list(summary)
    if not timed_out and failures > 0:
        return 1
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
