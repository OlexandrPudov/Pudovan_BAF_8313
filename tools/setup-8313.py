#!/usr/bin/env python3
# Налаштування середовища 1С8313 під платформу 8.3.13 і бази Acc_copy / UT_copy.
# Python-двійник setup-8313.ps1 (функціонально ідентичний, відмінності — нижче).
#
# Що робить (кожен крок можна пропустити ключем):
#   1. знаходить платформу 8.3.13 і прописує реальний шлях у конфіги, v8shim.json і скрипти;
#   2. прописує фактичний корінь проєкту (якщо папку перейменовано чи перенесено);
#   3. перевіряє набір навичок (.claude\skills — єдине джерело, без дублів vendor/);
#   4. перевіряє Python, v8unpack, Pillow, pwsh, git, node, політику виконання PowerShell
#      і COM-з'єднувач x86; з -Install ставить відсутні Python / PowerShell 7 / Git через winget;
#   5. копіює shcntx_ru.hbk з 8.3.13 і будує офлайн-довідку API (tools\platform-api-83);
#   6. вивантажує обидві бази в XML (src\acc, src\ut) через 1cv8 DESIGNER;
#   7. читає версію формату, режим сумісності й режим запуску і перемикає генератори навичок;
#   8. рахує звичайні й керовані форми, будує індекси вигрузок і пише звіт docs\env-8313.md.
#
# Запуск (звичайний користувач):
#   python P:\o.pudov\1С8313\tools\setup-8313.py -AccUser "Администратор" -UtUser "Администратор"
#   python P:\o.pudov\1С8313\tools\setup-8313.py -SkipDump -SkipApiIndex     # лише перевірка і звіт
#
# Паролі передавати через -AccPassword / -UtPassword (не зберігаються ніде, крім пам'яті процесу).
#
# Відмінності від .ps1 (групова політика AllSigned):
#   - ExecutionPolicy не змінюється (нею керує групова політика) — лише показується у звіті;
#   - COM-з'єднувач перевіряється за реєстром (без запуску powershell.exe), а -RegisterCom
#     не підвищує права, а друкує команду regsvr32 для адміністратора;
#   - крок 8 викликає rebuild-index.py, а не rebuild-index.ps1;
#   - заміна шляху-заглушки платформи не чіпає самі setup-8313.ps1 / setup-8313.py.
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys

parser = argparse.ArgumentParser(allow_abbrev=False)
parser.add_argument("-AccBase", dest="AccBase", default="P:\\o.pudov\\Acc_copy")
parser.add_argument("-UtBase", dest="UtBase", default="P:\\o.pudov\\UT_copy")
parser.add_argument("-AccUser", dest="AccUser", default="")
parser.add_argument("-AccPassword", dest="AccPassword", default="")
parser.add_argument("-UtUser", dest="UtUser", default="")
parser.add_argument("-UtPassword", dest="UtPassword", default="")
# напр. "C:\Program Files (x86)\1cv8\8.3.13.1690" — якщо автопошук не знайшов
parser.add_argument("-PlatformDir", dest="PlatformDir", default="")
# поставити відсутні Python / pwsh / Git через winget
parser.add_argument("-Install", dest="Install", action="store_true")
# показати команду реєстрації comcntr.dll (x86) — виконує адміністратор
parser.add_argument("-RegisterCom", dest="RegisterCom", action="store_true")
parser.add_argument("-SkipDump", dest="SkipDump", action="store_true")
parser.add_argument("-SkipApiIndex", dest="SkipApiIndex", action="store_true")
args = parser.parse_args()

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
report = []


def say(text):
    print(text, flush=True)
    report.append(text)


def ok(t):
    say(f"  [OK]   {t}")


def warn(t):
    say(f"  [WARN] {t}")


def bad(t):
    say(f"  [FAIL] {t}")


def read_utf8(path):
    with open(path, "rb") as fh:
        data = fh.read()
    bom = data[:3] == b"\xef\xbb\xbf"
    return data[3:].decode("utf-8", errors="replace") if bom else data.decode("utf-8", errors="replace"), bom


def write_utf8(path, text, bom):
    with open(path, "wb") as fh:
        fh.write((b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8"))


SELF_NAMES = {"setup-8313.ps1", "setup-8313.py"}
EXCLUDED_DIRS = {"node_modules", ".git", "src", "tmp", ".cache"}


def replace_in_project(old, new, include, skip_self=False):
    if old == new:
        return 0
    exts = tuple(e.lstrip("*").lower() for e in include)
    count = 0
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d.lower() not in EXCLUDED_DIRS]
        for name in files:
            if not name.lower().endswith(exts):
                continue
            if skip_self and name.lower() in SELF_NAMES:
                continue
            path = os.path.join(dirpath, name)
            try:
                text, bom = read_utf8(path)
            except OSError:
                continue
            if old in text:
                write_utf8(path, text.replace(old, new), bom)
                count += 1
    return count


def has(cmd):
    return shutil.which(cmd) is not None


def run_out(cmd, cwd=None):
    """Запускає команду, повертає (код, stdout); stderr іде на консоль (як у PS)."""
    try:
        r = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, text=True,
                           encoding="utf-8", errors="replace")
        return r.returncode, r.stdout
    except OSError as e:
        return -1, str(e)


def last_line(text):
    lines = [l for l in (text or "").splitlines()]
    return lines[-1] if lines else None


def version_key(name):
    try:
        return tuple(int(p) for p in name.split("."))
    except ValueError:
        return (0,)


say(f"== 1C8313: налаштування середовища ({datetime.datetime.now().strftime('%Y-%m-%d %H:%M')})")
say(f"корінь проєкту: {root}")

# ---------- 1. Платформа 8.3.13 ----------
say("\n[1] Платформа 8.3.13")
platform_dir = args.PlatformDir
if not platform_dir:
    cands = []
    for pf in (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", "")):
        pf = os.path.join(pf, "1cv8") if pf else ""
        if pf and os.path.isdir(pf):
            for d in sorted(os.listdir(pf)):
                full = os.path.join(pf, d)
                if (d.startswith("8.3.13.") and os.path.isdir(full)
                        and os.path.exists(os.path.join(full, "bin", "1cv8.exe"))):
                    cands.append(full)
    if cands:
        # найновіша версія; за рівних — перша знайдена (x86), як Sort-Object | Select -Last 1 у PS
        best = max(version_key(os.path.basename(c)) for c in cands)
        platform_dir = next(c for c in cands if version_key(os.path.basename(c)) == best)
if not platform_dir or not os.path.exists(os.path.join(platform_dir, "bin", "1cv8.exe")):
    bad("1cv8.exe 8.3.13 не знайдено. Вкажіть -PlatformDir 'C:\\Program Files (x86)\\1cv8\\8.3.13.xxxx'")
    sys.exit(1)
bin_dir = os.path.join(platform_dir, "bin")
x86 = "(x86)" in platform_dir.lower()
ok(f"платформа: {platform_dir} {'(x86)' if x86 else '(x64)'}")

# Заглушка складена з частин, щоб не потрапити під власну заміну
placeholder = "C:\\Program Files (x86)\\1cv8\\8.3.13." + "0000"
n1 = replace_in_project(placeholder, platform_dir, ["*.ps1", "*.json", "*.md", "*.py", "*.cmd"], skip_self=True)
n2 = replace_in_project(placeholder.replace("\\", "\\\\"), platform_dir.replace("\\", "\\\\"), ["*.json"], skip_self=True)
ok(f"шлях до платформи підставлено у файлах: {n1 + n2}")

shim_cfg = os.path.join(root, "tools", "v8shim", "v8shim.json")
if os.path.exists(shim_cfg):
    text, _bom = read_utf8(shim_cfg)
    j = json.loads(text)
    j["real1cv8"] = os.path.join(bin_dir, "1cv8.exe")
    out = json.dumps(j, ensure_ascii=False, indent=2) + ("\n" if text.endswith("\n") else "")
    write_utf8(shim_cfg, out, False)
    ok(f"v8shim.json → {j['real1cv8']}")

# ---------- 2. Корінь проєкту ----------
say("\n[2] Корінь проєкту")
declared = "P:\\o.pudov\\1С8313"
if os.path.normcase(root) != os.path.normcase(declared):
    inc = ["*.ps1", "*.json", "*.md", "*.py", "*.cmd"]
    n = replace_in_project(declared, root, inc)
    n += replace_in_project(declared.replace("\\", "\\\\"), root.replace("\\", "\\\\"), ["*.json"])
    n += replace_in_project(declared.replace("\\", "/"), root.replace("\\", "/"), ["*.json"])
    warn(f"проєкт лежить не в {declared} — шляхи замінено на {root} у {n} файлах")
else:
    ok(root)

# ---------- 3. Навички ----------
say("\n[3] Навички")
skills_dir = os.path.join(root, ".claude", "skills")
skills = [d for d in (os.listdir(skills_dir) if os.path.isdir(skills_dir) else [])
          if os.path.exists(os.path.join(skills_dir, d, "SKILL.md"))]
ok(f"навичок у .claude\\skills: {len(skills)} (посилання .claude/skills/... уже переписано на .claude/skills/)")

# ---------- 4. Програми ----------
say("\n[4] Програми")
if args.Install and has("winget"):
    wg = ["--accept-source-agreements", "--accept-package-agreements"]
    if not has("python"):
        subprocess.run(["winget", "install", "-e", "--id", "Python.Python.3.13", "--scope", "user"] + wg)
    if not has("pwsh"):
        subprocess.run(["winget", "install", "-e", "--id", "Microsoft.PowerShell"] + wg)
    if not has("git"):
        subprocess.run(["winget", "install", "-e", "--id", "Git.Git"] + wg)
    warn("після winget перезапустіть термінал, щоб оновився PATH, і запустіть скрипт ще раз")
py = "python" if has("python") else ("py" if has("py") else None)
if py:
    r = subprocess.run([py, "--version"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    ok("python: " + r.stdout.strip())
    for mod in ("v8unpack", "PIL"):
        r = subprocess.run([py, "-c", f"import {mod}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if r.returncode != 0:
            pkg = "pillow" if mod == "PIL" else mod
            warn(f"немає Python-пакета {pkg} — ставлю: {py} -m pip install --user {pkg}")
            r = subprocess.run([py, "-m", "pip", "install", "--user", pkg], stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, errors="replace")
            ll = last_line(r.stdout)
            if ll is not None:
                say(f"         {ll}")
        else:
            ok(f"python: {mod}")
else:
    bad("Python не знайдено — потрібен для більшості навичок (запустіть з -Install або поставте Python 3.13)")
if has("pwsh"):
    _c, o = run_out(["pwsh", "-NoProfile", "-Command", "$PSVersionTable.PSVersion.ToString()"])
    ok(f"pwsh: {o.strip()}")
else:
    warn("PowerShell 7 (pwsh) не знайдено — частина скриптів навичок вимагає pwsh")
if has("git"):
    _c, o = run_out(["git", "--version"])
    ok(f"git: {o.strip()}")
else:
    warn("git не знайдено — потрібен лише для db-load-git")
if has("node"):
    _c, o = run_out(["node", "--version"])
    ok(f"node: {o.strip()}")
else:
    warn("Node.js не знайдено — потрібен лише для web-test / Playwright")


def read_reg(hive, path, name, view=0):
    try:
        import winreg
        with winreg.OpenKey(hive, path, 0, winreg.KEY_READ | view) as k:
            return winreg.QueryValueEx(k, name)[0]
    except Exception:
        return None


# ExecutionPolicy лише показується: нею керує групова політика, скрипт її не змінює.
try:
    import winreg
    ps_key = r"SOFTWARE\Microsoft\PowerShell\1\ShellIds\Microsoft.PowerShell"
    pol_key = r"SOFTWARE\Policies\Microsoft\Windows\PowerShell"
    scopes = [
        ("MachinePolicy", read_reg(winreg.HKEY_LOCAL_MACHINE, pol_key, "ExecutionPolicy")
         if read_reg(winreg.HKEY_LOCAL_MACHINE, pol_key, "EnableScripts") is not None else None),
        ("UserPolicy", read_reg(winreg.HKEY_CURRENT_USER, pol_key, "ExecutionPolicy")
         if read_reg(winreg.HKEY_CURRENT_USER, pol_key, "EnableScripts") is not None else None),
        ("Process", os.environ.get("PSExecutionPolicyPreference") or None),
        ("CurrentUser", read_reg(winreg.HKEY_CURRENT_USER, ps_key, "ExecutionPolicy")),
        ("LocalMachine", read_reg(winreg.HKEY_LOCAL_MACHINE, ps_key, "ExecutionPolicy")),
    ]
except ImportError:
    scopes = []
eff_scope, eff = next(((s, v) for s, v in scopes if v), ("LocalMachine", "Restricted"))
listing = ", ".join(f"{s}={v or 'Undefined'}" for s, v in scopes)
if eff_scope in ("MachinePolicy", "UserPolicy"):
    if eff.lower() in ("allsigned", "restricted"):
        warn(f"ExecutionPolicy: {eff} (групова політика, {eff_scope}) — непідписані .ps1 не запускаються; "
             f"скрипти навичок і tools — Python (.py). Не змінюється. [{listing}]")
    else:
        ok(f"ExecutionPolicy: {eff} (групова політика, {eff_scope}) [{listing}]")
elif eff.lower() in ("allsigned", "restricted", "undefined"):
    warn(f"ExecutionPolicy: {eff} ({eff_scope}) — непідписані .ps1 не запускаються; "
         f"скрипти навичок і tools — Python (.py). [{listing}]")
else:
    ok(f"ExecutionPolicy: {eff} ({eff_scope}) [{listing}]")

# COM-з'єднувач потрібен db-query; реєструється розрядністю платформи.
# Перевірка — за реєстром (у поданні x86 або x64), без запуску powershell.exe.
com_dll = os.path.join(bin_dir, "comcntr.dll")
com_ok = False
try:
    import winreg
    view = winreg.KEY_WOW64_32KEY if x86 else winreg.KEY_WOW64_64KEY
    clsid = read_reg(winreg.HKEY_CLASSES_ROOT, r"V83.COMConnector\CLSID", "", view)
    if clsid:
        server = read_reg(winreg.HKEY_CLASSES_ROOT, rf"CLSID\{clsid}\InprocServer32", "", view)
        com_ok = bool(server) and os.path.exists(os.path.expandvars(server.strip('"')))
except Exception:
    pass
regsvr = "C:\\Windows\\SysWOW64\\regsvr32.exe" if x86 else "C:\\Windows\\System32\\regsvr32.exe"
if com_ok:
    ok("V83.COMConnector зареєстровано")
elif args.RegisterCom:
    warn(f"V83.COMConnector не зареєстровано; реєстрацію виконує адміністратор: {regsvr} \"{com_dll}\"")
else:
    warn(f"V83.COMConnector не зареєстровано (потрібен для db-query). Від адміністратора: {regsvr} \"{com_dll}\"")

# ---------- 5. Довідка API 8.3.13 ----------
say("\n[5] Офлайн-довідка API (Синтакс-Помічник 8.3.13)")
api_dir = os.path.join(root, "tools", "platform-api-83")
hbk_dir = os.path.join(api_dir, "hbk")
hbk_src = os.path.join(bin_dir, "shcntx_ru.hbk")
if os.path.exists(hbk_src):
    os.makedirs(hbk_dir, exist_ok=True)
    shutil.copy2(hbk_src, hbk_dir)
    uk = os.path.join(bin_dir, "shcntx_uk.hbk")
    if os.path.exists(uk):
        shutil.copy2(uk, hbk_dir)
    ok("скопійовано shcntx_ru.hbk → tools\\platform-api-83\\hbk")
else:
    warn(f"немає {hbk_src} (Синтакс-Помічник не встановлено разом із платформою?)")
if not args.SkipApiIndex and py and os.path.exists(os.path.join(hbk_dir, "shcntx_ru.hbk")):
    for script in ("extract-hbk.py", "build-index.py"):
        _c, o = run_out([py, script], cwd=api_dir)
        ll = last_line(o)
        if ll is not None:
            say(f"         {ll}")
    if os.path.exists(os.path.join(api_dir, "index.json")):
        ok("index.json зібрано")
    else:
        bad("index.json не зібрано")

# ---------- 6. Вигрузка баз ----------
bases = [
    {"Id": "acc", "Path": args.AccBase, "User": args.AccUser, "Pwd": args.AccPassword},
    {"Id": "ut", "Path": args.UtBase, "User": args.UtUser, "Pwd": args.UtPassword},
]
v8 = os.path.join(bin_dir, "1cv8.exe")
if not args.SkipDump:
    say("\n[6] Вигрузка конфігурацій у XML (1cv8 DESIGNER /DumpConfigToFiles)")
    for b in bases:
        if not os.path.exists(os.path.join(b["Path"], "1Cv8.1CD")):
            bad(f"{b['Id']}: немає {b['Path']}\\1Cv8.1CD")
            continue
        out_dir = os.path.join(root, "src", b["Id"])
        os.makedirs(out_dir, exist_ok=True)
        log = os.path.join(root, "tmp", f"dump-{b['Id']}.log")
        os.makedirs(os.path.dirname(log), exist_ok=True)
        dump_args = ["DESIGNER", f'/F"{b["Path"]}"', "/DisableStartupDialogs", "/DisableStartupMessages",
                     "/DumpConfigToFiles", f'"{out_dir}"', "-Format", "Hierarchical", "/Out", f'"{log}"']
        if b["User"]:
            dump_args.append(f'/N"{b["User"]}"')
        if b["Pwd"]:
            dump_args.append(f'/P"{b["Pwd"]}"')
        say(f"  {b['Id']}: вивантажую {b['Path']} → {out_dir} (це може тривати 5–20 хв)...")
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0  # SW_HIDE
        p = subprocess.run(f'"{v8}" ' + " ".join(dump_args), startupinfo=si)
        log_text = ""
        if os.path.exists(log):
            with open(log, "r", encoding="mbcs", errors="replace") as fh:
                log_text = fh.read()
        if p.returncode == 0 and os.path.exists(os.path.join(out_dir, "Configuration.xml")):
            ok(f"{b['Id']}: вигрузку завершено")
        else:
            bad(f"{b['Id']}: код {p.returncode}. Лог: {log}\n{log_text}")

# ---------- 7. Формат, режим сумісності, режим запуску ----------
say("\n[7] Формат вигрузки і режими")
facts = {}
for b in bases:
    cfg = os.path.join(root, "src", b["Id"], "Configuration.xml")
    if not os.path.exists(cfg):
        warn(f"{b['Id']}: немає вигрузки — пропускаю")
        continue
    x, _ = read_utf8(cfg)
    I = re.IGNORECASE

    def first(pattern, default):
        m = re.search(pattern, x, I)
        return m.group(1) if m else default

    fv = first(r'<MetaDataObject[^>]*\sversion="([^"]+)"', "?")
    cm = first(r"<CompatibilityMode>([^<]+)</CompatibilityMode>", "?")
    rm = first(r"<DefaultRunMode>([^<]+)</DefaultRunMode>", "?")
    nm = first(r"<Name>([^<]+)</Name>", "?")
    ver = first(r"<Version>([^<]*)</Version>", "")
    langs = ", ".join(re.findall(r"<Language>([^<]+)</Language>", x, I))
    ord_n = man_n = 0
    for dirpath, _dirs, files in os.walk(os.path.join(root, "src", b["Id"])):
        if os.path.basename(dirpath).lower() != "forms":
            continue
        for name in files:
            if not name.lower().endswith(".xml"):
                continue
            ft, _ = read_utf8(os.path.join(dirpath, name))
            m = re.search(r"<FormType>(\w+)</FormType>", ft, I)
            kind = (m.group(1) if m else "?").lower()
            if kind == "ordinary":
                ord_n += 1
            elif kind == "managed":
                man_n += 1
    facts[b["Id"]] = {"Format": fv, "Compat": cm}
    ok(f"{b['Id']}: {nm} {ver} | формат {fv} | режим сумісності {cm} | запуск {rm} | мови: {langs} | "
       f"форм: звичайних {ord_n}, керованих {man_n}")
if "acc" in facts and "ut" in facts and facts["acc"]["Format"].lower() != facts["ut"]["Format"].lower():
    warn(f"бази вивантажено в різних форматах ({facts['acc']['Format']} / {facts['ut']['Format']}) — "
         f"генератори беруть формат із вигрузки, запасне значення — з acc")
src_for = "acc" if "acc" in facts else ("ut" if "ut" in facts else None)
if src_for and py:
    _c, o = run_out([py, os.path.join(root, "tools", "set-format-version.py"), "--detect",
                     os.path.join(root, "src", src_for)])
    for line in o.splitlines():
        say(f"  {line}")
    if facts[src_for]["Compat"].lower() != "version8_2_13":
        warn(f"режим сумісності {facts[src_for]['Compat']}, а правила 1c-compat-8213 написані під "
             f"Version8_2_13 — перевірте навичку")

# ---------- 8. Індекси вигрузок і звіт ----------
say("\n[8] Індекси вигрузок")
for id_ in facts:
    r = subprocess.run([sys.executable, os.path.join(root, "tools", "rebuild-index.py"),
                        "-ConfigPath", os.path.join(root, "src", id_),
                        "-OutFile", f".cache\\{id_}-index.json", "-Force"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode == 0:
        ok(f"{id_}: .cache\\{id_}-index.json")
    else:
        msg = last_line(r.stderr) or f"код {r.returncode}"
        warn(f"{id_}: індекс не зібрано — {msg}")

report_path = os.path.join(root, "docs", "env-8313.md")
body = "# Стан середовища 1С8313\n\n```\n" + "\n".join(report) + "\n```\n"
write_utf8(report_path, body, True)
say(f"\nЗвіт: {report_path}")
sys.exit(0)
