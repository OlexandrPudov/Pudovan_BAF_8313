# Що потрібно для середовища 1С8313

Усе перевіряє `python tools\setup-8313.py` (лише перевірка й звіт: `-SkipDump -SkipApiIndex`;
звіт — `docs\env-8313.md`). Запускати з `P:\o.pudov\1С8313`, а не з UNC-шляху `\\netstar2\…`.

**`.ps1` на цій машині не запускаються**: групова політика `UserPolicy = AllSigned`. Її не
обходимо. Усі скрипти навичок і `tools\` мають `.py`-двійників, їх і запускаємо.

## Обов'язково (стан на 06.11.2026)

| Програма | Навіщо | Стан |
|---|---|---|
| Платформа 1С **8.3.13.1809** (x86 і x64) разом із Синтакс-Помічником | вигрузка/завантаження, збирання EPF/ERF, довідка API | ✅ встановлено |
| COM-з'єднувач `V83.COMConnector` 8.3.13 | `db-query`, проби | ✅ зареєстровано (x86 і x64). Якщо треба повторно — `setup-8313.py -RegisterCom` друкує команду для адміністратора |
| Python 3.15 + `v8unpack`, `pillow`, `lxml`, `psutil`, `pywin32`, `comtypes` | скрипти навичок, довідка API, COM, UI-тести клієнта | ✅ встановлено (`python -m pip install --user …`) |

## За потреби

| Програма | Для чого | Стан |
|---|---|---|
| Git for Windows (або PortableGit/MinGit у профіль користувача) | версіонування проєкту, `db-load-git` | ❌ немає: проксі організації блокує завантаження з GitHub. Поставити адміністратор або з дозволеного джерела |
| BSL Language Server (`bsl-language-server_win.zip` → `tools\bsl-language-server\`) | MCP `bsl-ls`, статичний аналіз BSL. Збірка Windows самодостатня | ❌ немає |
| OneScript 2.2 + `opm install vanessa-runner` | MCP `vrunner`, BDD-прогони (`tools\vanessa\run-vrunner.py`) | ❌ немає |
| Vanessa-Automation single-EPF + Vanessa-ADD | BDD-сценарії в клієнті (`tools\vanessa\run-vanessa.py`, `build-bddrunner-uk.py`) | ❌ немає |
| Java 8 | не потрібна (є, але BSL LS її не вимагає) | — |

## Чого не потрібно

- `ibcmd`: у 8.3.13 його немає, навички працюють через `1cv8 DESIGNER`.
- PowerShell 7: скрипти запускаються через Python.
- Платформа 8.3.19+, EDT, Docker, платні MCP-сервери.
- Apache, Node.js і публікація бази: HTTP-міст і веб-клієнт для цих баз не використовуються.

## Довідка API 8.3.13

`setup-8313.py` (без `-SkipApiIndex`) копіює `shcntx_ru.hbk` з каталогу `bin` платформи в
`tools\platform-api-83\hbk\` і будує `index.json` (~18 хв на мережевому диску). Вручну:

```powershell
cd P:\o.pudov\1С8313\tools\platform-api-83
python extract-hbk.py; python build-index.py; python platform83.py stats
```

## Формат XML-вигрузки

Обидві бази вивантажено у формат **2.7** (перевірено з `src\acc\Configuration.xml`).
Генератори навичок налаштовані на нього:

```powershell
python tools\set-format-version.py --detect src\acc     # або --format 2.7 --compat Version8_2_13
python tools\set-format-version.py --show
```
