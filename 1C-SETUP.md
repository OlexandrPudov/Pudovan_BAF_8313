# Що потрібно для середовища 1С8313

Усе перевіряє `python tools\setup-8313.py` (лише перевірка й звіт: `-SkipDump -SkipApiIndex`;
звіт — `docs\env-8313.md`). Запускати з `P:\o.pudov\1С8313`, а не з UNC-шляху `\\netstar2\…`.

**Усі програми ставляться лише в `tools\` цього проєкту** (Git → `tools\git\`, ADD →
`tools\add\6.9.5\content\`, OneScript → `tools\oscript-2.2.1\`, VA →
`tools\vanessa-automation\vanessa-automation-single.epf`, BSL LS → `tools\bsl-language-server\`).
Скрипти шукають їх саме там. Дистрибутиви кладіть у `distr\`.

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
| Git (MinGit 2.56.0.4) | версіонування проєкту, `db-load-git` | ✅ `tools\git\MinGit-2.56.0.4\cmd` (у PATH користувача; SHA256 збігся з офіційним релізом). Репозиторій проєкту створено 06.11.2026 |
| BSL Language Server (`bsl-language-server_win.zip` → `tools\bsl-language-server\`) | MCP `bsl-ls`, статичний аналіз BSL. Збірка Windows самодостатня | ✅ **1.0.7** у `tools\bsl-language-server\1.0.7\` (SHA256 збігся з релізом). MCP для Claude Code — `.mcp.json` → `tools\mcp\bsl-ls-mcp.cmd acc|ut` (сервери `bsl-ls-acc`, `bsl-ls-ut`); для OpenCode — `.opencode\opencode.json`. Перевірено: старт ~16 с на `src\ut` |
| OneScript 2.2.1 | рушій для vanessa-runner | ✅ `tools\oscript-2.2.1\` (`oscript -version` → 2.2.1; exe не підписаний, завантажено з oscript.io) |
| Пакети OneScript `vanessa-runner`, `add` (+ ~20 залежностей: autumn, v8runner, ibcmdrunner, v8find, autumn-mcp…) | MCP `vrunner`, BDD-прогони (`tools\vanessa\run-vrunner.py`) | ⚠️ встановлено 06.11.2026 з вихідних кодів GitHub (43 пакети, `hub.oscript.io` закритий): `python -I tools\vanessa\install-oscript-packages.py vanessa-runner@3.0.2 add`. Список версій — `tools\oscript-2.2.1\lib\installed-from-github.json`, копія попередньої `lib` — `backup\oscript-2.2.1-lib-before-pkgs`. `vrunner` запускається (довідка виводиться); MCP — `.mcp.json` → `tools\mcp\vrunner-mcp.cmd` (сервер `vrunner`). Якщо після ручного копіювання пакета бракує `lib.config` — `install-oscript-packages.py --fix-libconfig` |
| Vanessa-ADD 6.9.5 | `bddRunner.epf`, `xddTestRunner.epf` (`build-bddrunner-uk.py`) | ✅ `tools\add\6.9.5\content`; перевірено: 8.3.13 відкриває `bddRunner.epf` |
| Vanessa-Automation single-EPF | BDD-сценарії в клієнті (`tools\vanessa\run-vanessa.py`) | ✅ **1.2.043.1** у `tools\vanessa-automation\vanessa-automation-single.epf` (SHA256 збігся з релізом). Перевірено 06.11.2026: конфігуратор 8.3.13 вивантажує EPF у файли без помилок (592 файли, формат 2.7). Прогін сценаріїв у клієнті ще не перевірено. Поруч лежить `VAExtension.1.21.cfe` з того ж релізу (SHA256 збігся); у бази не завантажено — розширення потребують режиму сумісності 8.3.x, а в Acc/UT він 8.2.x. `vanessa-automation-1.2.043.47.zip` у `distr\` — вихідний код, не потрібен |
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
