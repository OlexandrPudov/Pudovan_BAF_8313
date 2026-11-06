# 1C-SETUP — налаштування AI-навичок (Skills) для роботи з 1С

Опис того, що встановлено для роботи над базою **`D:\DB83\DemoBAS`**
(BAS Бухгалтерия 2.1.34.2, файлова ІБ, платформа 8.3.19.1150).

## 1. Джерела навичок

Підключені як зовнішні джерела в `.opencode/opencode.json` (ключ `skills`) —
файли **не копіюються** в `.opencode/skills/`, а читаються з теки `vendor`.

| Джерело | Тека | Навичок | Роль |
|---------|------|---------|------|
| `Nikolay-Shirokov/cc-1c-skills` (гілка `port-opencode`) | `.opencode/vendor/cc-1c-skills-port-opencode/.opencode/skills` | 83 | Основний набір: PowerShell + 1С CLI, працює **без MCP** (81 з гілки + `1c-client-test` і `db-query` з `main`, див. 1.1.1) |
| `Arman-Kudaibergenov/1c-ai-development-kit` | `.opencode/vendor/1c-ai-development-kit-master/.claude/skills` | 55 | Додатковий набір |
| `comol/ai_rules_1c` | `.opencode/vendor/ai_rules_1c/skills` | 24 | Додатковий набір + `v8unpack-cf` |
| власна навичка | `.opencode/skills/1c-modules` | 1 | Особливості вигрузки BAS у `D:\DB83\DemoBAS` |

Порядок у масиві = пріоритет: **останній перемагає** при однакових ID.
Тому `cc-1c-skills` стоїть останнім і перекриває однойменні навички інших наборів
(`cf-edit`, `meta-edit`, `form-compile`, `db-dump-cf` тощо).

**Ліцензії джерел** (важливо, якщо проєкт колись публікуватиметься):

- `cc-1c-skills` — **MIT** (`LICENSE`, 1096 B);
- `1c-ai-development-kit` — **AGPL-3.0** (переліцензовано 2026-05-25, до того MIT;
  у vendored копії повний AGPL-текст і `COPYRIGHT` з комерційним контактом автора).
  Локальне використання без обмежень, але поширення проєкту разом із цією текою
  тягне зобов'язання AGPL (розкриття джерел) або комерційну ліцензію;
- `ai_rules_1c` — файлу ліцензії у vendored копії **немає** (лише `skills/`),
  умови невідомі;
- навички з `Desko77` і власні — MIT.

**Дублікати за призначенням — навмисні.** Kit v1.1.0 консолідував 14 дрібних
навичок у 5 (`epf-expert`, `mxl-expert`, `role-expert`, `subsystem-expert`,
`inspect`, `validate`), а `cc-1c-skills` лишає гранулярні (`epf-build`, `epf-dump`,
`mxl-compile`, `role-compile`, `*-info`, `*-validate`). Імена різні, тому в списку
видно обидва рівні: консолідований — для типового циклу, гранулярний — коли
потрібна одна конкретна дія.

### 1.1.1. Стан снепшоту `cc-1c-skills` і що з нього взято точково

**Джерело — оригінал `Nikolay-Shirokov/cc-1c-skills` (745★), гілка `port-opencode`.**
Форк `ivanarama/cc-1c-skills` (1★, `main`) — це той самий набір, але відстає:
останній push 2026-09-24 проти 2026-10-29 в оригіналі. Брати з форку не треба.

Наш вендор **оновлено 2026-10-29 до коміту `0a791a97`** гілки `port-opencode`
(180 файлів у 45 навичках + 4 нові файли `web-test` + маркер `.cc-1c-skills.json`).
Оновлення точкове, по файлах — `tools\update-cc-1c-skills.ps1` (копіює лише відмінне
й повторно застосовує наш патч 1 до `web-*`). Сьогоднішня розбіжність з апстрімом —
**рівно 4 файли** (`web-info`, `web-publish`, `web-stop`, `web-unpublish`), решта
збігається байт-у-байт. Деталі, склад змін, резервна копія й перевірки —
`LOCAL-PATCHES.md`, розділ «Оновлення до свіжого `port-opencode`».

Що взято/додано понад апстрім:

1. **`1c-client-test`** — взято з гілки `main` (у `port-opencode` його немає) і
   адаптовано: `${CLAUDE_SKILL_DIR}` → `.opencode/skills/1c-client-test`.
   Це runtime-перевірка **товстого/тонкого клієнта** (UI Automation) — те, чого не
   дає `codex-test-bridge` (той вимагає встановленого розширення).
   Перевірено на DemoBAS: 9 дій, `Status: passed`, 20,6 с
   (`tmp\client-test3\`: `result.json`, `ui-tree.json`, `windows.json`, скріншоти).
   **Пастка:** `.v8-project.json` вказує `v8path = tools\v8shim`, а там немає
   `1cv8c.exe`, тому тонкий/товстий клієнт запускається лише з явним
   `-V8Path "C:\Program Files\1cv8\8.3.19.1150\bin"`.
2. **Junction-и `.opencode\skills\<id>`** на всі навички набору. Усі SKILL.md
   посилаються на `".opencode/skills/<id>/scripts/…"`, а файли лежать у
   `vendor/…/.opencode/skills/…`; без junction-ів ці шляхи не існували
   (перевірено: `skills\epf-build` був відсутній). Тепер шляхи з документації
   робочі, оновлення вендора підхоплюється без переписування SKILL.md.
3. **`db-query`** — навичка read-only запитів через COMConnector, взята з гілки
   `main`. Працює: компонент `V83.COMConnector` зареєстровано (вручну, з правами
   адміністратора, 32-бітним `SysWOW64\regsvr32.exe`), перевірено на DemoBAS
   (`Справочник.Валюты` → 4 рядки). **Платформа тут 32-бітна** (`1cv8.exe` і
   `comcntr.dll` — x86), тому скрипт запускається лише 32-бітним інтерпретатором:
   `C:\Windows\SysWOW64\WindowsPowerShell\v1.0\powershell.exe`. Звичайний
   `powershell.exe` (x64) дає `Class not registered`, а `scripts/db-query.py`
   на цій машині непридатний (Python x64). Деталі — `LOCAL-PATCHES.md`, патч 3.

### 1.1. Точково взяті навички з `Desko77/claude-code-skills-1c`

Не як джерело, а як **п'ять скопійованих навичок** в `.opencode/skills/` (решта 116
навичок набору дублює наявні або вимагає EDT/платних MCP — див.
`docs/desko77-vs-local.md`). MIT, PowerShell + Python, без платформи й без MCP.

| Навичка | Розмір | Роль |
|---------|--------|------|
| `1c-config-index` | 66 KB | XML-вигрузка → один JSON-індекс (`objects`, `types`, `commonModules`), точкові запити `-Object` / `-Find` |
| `1c-query-validate` | 41 KB | Перевірка **тексту запиту**: таблиці, ТЧ, віртуальні таблиці регістрів, поля |
| `1c-bsl-validate` | 117 KB | Виклики загальних модулів (модуль існує + метод експортний); `-Catalog` — lint по реєстру з 28 правил |
| `1c-bsp-api` | 2,0 MB | Довідник БСП: 2624 методи в 284 модулях (3.1.11 і 3.2.1), сигнатури, контексти, 372 обробники; `check` неіснуючого виклику |
| `1c-ssl-patterns` | 324 KB | 38 довідників прикладних сценаріїв БСП — яким механізмом робити задачу і в якому порядку |

Три перші працюють **по індексу**, тому порядок: спершу `1c-config-index`, далі дві інші
з `-IndexPath`. Дві останні — чистий текст/довідник, платформа не потрібна:

```powershell
python skills\1c-bsp-api\scripts\bsp-api.py check ОбщегоНазначения.ЗначениеРеквизитаОбъекта
# → "есть, Функция ... Экспорт", код 0; для вигаданого методу — код 1 і список схожих імен
```

**Перевірено на цій базі (BAS 2.1.34.2, формат вигрузки 2.12, 8.3.19):**

- індекс: 4001 об'єкт (3798 з `ChildObjects` + 203 вкладені підсистеми), 751 ЗМ,
  5763 типи, 4,7 MB, збірка **65–72 с**;
- точкові запити — 0,65–0,75 с (разом із стартом PowerShell);
- `query-validate` ловить одрукарки в імені таблиці, поля й віртуальної таблиці;
- `bsl-validate` на `ОбщегоНазначения` (531 KB): 85 викликів за 2,6 с;
  `-Catalog` — ~1 с на модуль, `exit 1` при знахідках + `EVIDENCE` JSON.

**Особливості, які треба знати:**

- `query-validate` повертає **exit 0 навіть при warnings** — для гейта парсити
  рядок `Result: N warnings`, а не `$LASTEXITCODE`.
- У `bsl-validate -Catalog` реєстр правил (`catalog-rules.json`, 28 правил) лежить
  поруч зі скриптом — окремо ставити `1c-code-review` не потрібно.
- Шляхи в SKILL.md цих навичок — `skills/<id>/scripts/...` від кореня проєкту.
  Щоб не патчити файли, у корені створено **junction** `skills` → `.opencode\skills`
  (`mklink /J`), тому шляхи працюють як є і переживають оновлення.
- Індекс — `.cache\demobas-index.json` (4,7 MB), тека в `.gitignore`; перебудова
  після кожного `db-dump-xml` або зміни конфігурації.

**Виявлені на прогоні обмеження й лагодження (2026-10-23):**

1. `query-validate` **не перевіряє поля віртуальних таблиць регістрів бухгалтерії**.
   `РегистрБухгалтерии.Хозрасчетный.Остатки` дає `Полей проверено: 0` і пропускає
   `О.КоличествоОстатокДтХ` без зауваження (поля залежать від субконто, статично не
   знаються). Для БАС це головний тип регістрів — імена таблиць/віртуальних таблиць
   ловляться, а поля в них треба перевіряти очима або платформою.
   Накопичувальні й інформаційні регістри перевіряються повністю (з параметрами
   в дужках і без них).
2. `bsl-validate.ps1` **падав на модулі з однорядковим запитом**:
   `[System.Char] does not contain a method named 'Contains'` — `Split-BslLines`
   на однорядковому тексті повертає рядок, PowerShell його розгортає, і `$lines[0]`
   стає `[char]`. Локально виправлено в `Get-QueryPacks`:
   `$lines = @(Split-BslLines $inner)` (BOM збережено). Після оновлення навички
   патч треба повторити. Обхід без патчу — Python-версія:
   `python skills\1c-bsl-validate\scripts\bsl-validate.py …` (працює ідентично,
   на 355 KB модулі 0,4 с проти 2 с у PS).
3. `-Catalog` на нашому коді дає шум: `MODEL-14` (ланцюжок Если-ИначеЕсли без Иначе —
   13 спрацювань на великому модулі), `QUERY-16` (псевдонім `КАК Период`/`КАК Остатки`
   — типове для 1С, не дефект), `QUERY-18` (`ПЕРВЫЕ 0` у нашому способі отримати
   список полів). Корисні з 28 правил — `MODEL-21` (`ТекущаяДата` замість
   `ТекущаяДатаСеанса`), `MODEL-18` (голий `Исключение`), `SEC-01` (конкатенація
   в текст запиту), `CLIENT-04` (`Сообщить` замість БСП).

Оновлення — повторним завантаженням тих самих файлів:

```powershell
$r = Invoke-RestMethod "https://api.github.com/repos/Desko77/claude-code-skills-1c/git/trees/main?recursive=1" -Headers @{'User-Agent'='opencode'}
# для кожного з трьох id: skills/<id>/* → .opencode\skills\<id>\
```

### 1.2. Пакет C з того ж набору: ЗУП, КД 2.0/3.1, Cleverence, MCP-toolkit

Доставлено **на прохання користувача** (2026-10-23) — раніше ці навички були
свідомо пропущені як «немає відповідних баз». Виявилось, що бази є: КД на
`D:\DB83\Conversion21` (319 MB) і `D:\DB83\Conversion30` (85 MB).

| Навичка | Розмір | Роль | Що потрібно ззовні |
|---------|--------|------|--------------------|
| `zup-hr-api-reference` | 59 KB | Довідник API ЗУП 3.1 (`КадровыйУчет`, `КадровыйУчетРасширенный`, `ЗарплатаКадры`, середній заробіток, нарахування, допомоги й обмін із СФР/СЭДО, звітність, подання СКД) | нічого — чистий текст |
| `kd2-rules` | 165 KB | КД 2.0: ПКО/ПКС/ПКЗ/ПВД/ПОД, схема XML правил, шаблони BSL, troubleshooting | **працює**: жива ІБ `D:\DB83\Conversion21` через проксі `:6003`, канал `conv21` |
| `kd31-rules` | 95 KB | КД 3.1: тіньова модель (Релизы/Объекты/Свойства), шар формату EnterpriseData, генерація модуля менеджера обміну | **працює** на КД **3.0.5.3** (`D:\DB83\Conversion30`) — проксі `:6003`, канал `conv30`, `-Port 6003`; бази саме 3.1 на машині немає |
| `cleverence-mslx` | 38 KB | Cleverence Mobile SMARTS: граф дій `.mslx`, переходи, `CL_`-копії вендорських операцій, онлайн-виклик 1С, КМ/КІЗ | нічого — чистий текст + python-інспектор |
| `1c-mcp-toolkit` | 107 KB + 1,8 MB EPF | Транспорт: REST `:6003/api/*` до живої ІБ (12 ендпоінтів), `health-probe.ps1`, `start-1c.ps1` | **працює через proxy** (`tools\mcp-toolkit\start-proxy.ps1`); вбудований сервер (native `MCPHttp`) на 8.3.19 не завантажується |

**Локальні зміни в цих копіях (будуть перезаписані при оновленні):**

- `kd2-rules/scripts/kd2_query.ps1`, `kd2_exec.ps1` і `kd31-rules/scripts/kd31_query.ps1`,
  `kd31_exec.ps1` — PowerShell-обгортки над `curl.exe`: у PS 5.1 `curl` це alias на
  `Invoke-WebRequest`, а кирилиця в аргументах б'ється кодуванням консолі, тому
  payload пишеться UTF-8-файлом. Порт: `-Port` → `$env:KD2_PORT`/`$env:KD31_PORT`
  → 6003/6011; `-PayloadOnly` друкує JSON без запиту (перевірка кодування).
  Оригінальні `.sh` лишились (потребують bash+jq, яких на машині немає).
- `kd2-rules/SKILL.md` і `kd31-rules/SKILL.md` — доданий розділ про обгортки.
- `1c-mcp-toolkit/scripts/health-probe.ps1`, `start-1c.ps1`, `stop-1c.ps1` —
  доданий **BOM** (були UTF-8 без BOM, PS 5.1 читав кирилицю як CP1251 і
  `start-1c.ps1`/`stop-1c.ps1` не парсились: `Missing closing ')'`).
- `1c-mcp-toolkit/scripts/start-1c.ps1` — `[AllowEmptyString()]` на `$Password`
  (у цих базах пароль порожній, а PS 5.1 інакше відкидає аргумент) і запис
  `params.json` / nonce через `UTF8Encoding($false)`: PS 5.1 писав BOM, а 1С
  очікує UTF-8 без BOM.
- `kd2-rules/scripts/kd2_query.ps1`, `kd2_exec.ps1`, `kd31-rules/scripts/kd31_query.ps1`,
  `kd31_exec.ps1` — параметр `-Channel` (кілька баз на одному проксі): типово
  `conv21` / `conv30`, перекривається `$env:KD2_CHANNEL` / `$env:KD31_CHANNEL`;
  канал додається до URL як `?channel=…`.
- `cleverence-mslx/scripts/mslx_inspect.py` — виправлений docstring: «flat structure»
  була в списку того, що інспектор нібито ловить, хоча `validate()` перевіряє лише
  підвішені переходи й баланс кнопок; тепер написано чесно — структура видна в
  дампі, але помилкою не вважається. Логіка не змінювалась.

**Перевірено на цій машині:**

- `mslx_inspect.py` знайшов підвішений перехід (`DANGLING`) і розбіжність масивів
  кнопок (`BUTTON IMBALANCE`) на форматних фікстурах, `exit 1`; офлайн-самотест
  `tools\mslx-selftest\run.ps1` — **3/3 PASS**, коректний граф дає `exit 0` і
  читабельний дамп з ієрархією за `indent`;
- `health-probe.ps1` обійшов порти (усі мертві — toolkit не запущено);
- `-PayloadOnly` для всіх чотирьох обгорток дає коректний UTF-8 JSON з кирилицею;

**Чому немає реального прогону `.mslx`:** Mobile SMARTS на машині не встановлено,
`.mslx` на дисках не знайдено, а у відкритому доступі їх немає — це конфігурації
вендора/користувачів усередині продукту. Перевірено: GitHub (теми `cleverence`,
`mobilesmarts`, репозиторії `dr-den/Cleverence-*`, `forttran/MobileSmartsServer` —
там лише плагіни й SDK, жодного `.mslx`), пошук коду (grep.app/searchcode недоступні
з цієї машини), сайти `cleverence.ru` / `mobilesmarts.ru` / `kb.cleverence.ru`
(таймаут), `cleverence.com` (відкривається, документації з прикладами немає).
Тому замість реального файлу — **самотест** `tools\mslx-selftest\`: три форматні
фікстури (`good` — коректний граф з `KeyJumps`, `ConditionAction`, меню на 2 кнопки,
`OperationAction` з In/Out-мапінгом; `bad` — підвішений перехід і розсинхрон
кнопок) плюс `run.ps1`, який звіряє коди виходу й тексти повідомлень. Коли
з'явиться справжній `.mslx` — достатньо прогнати на ньому інспектор, формат
фікстур збігається з описаним у `references/graph-mechanics.md`.

### 1.2.1. MCP-toolkit: робочий режим — proxy (перевірено 2026-10-23)

**Вбудований сервер не працює.** `start-1c.ps1 -AutoStart` (mode=embedded) на
8.3.19.1150 падає ще до старту сервера:

```
Ошибка загрузки компоненты MCPHttp: {ВнешняяОбработка.MCPToolkit.Форма.Форма.Форма(19206)}:
Тип не визначений (AddIn.MCPHttp.MCPHttpTransport)
```

Це не відсутня залежність: `Template.bin` компоненти (548 352 байт, PE x64 0x8664)
завантажується через `LoadLibraryW`, MSVC runtime (`msvcp140`, `vcruntime140`,
`vcruntime140_1`) у системі є, у `ExtCompT` лише `registry.xml`. Тобто компонента
не реєструється платформою в цьому оточенні — лікується не встановленням DLL.

**Proxy працює без native-компоненти.** Один Python-процес обслуговує кілька баз
через канали; 1С лише опитує `/1c/poll?channel=…` (long-poll, 204 без команд).

| Що | Де |
|---|---|
| Джерела проксі | `C:\Tools\1c-mcp-toolkit\1c-mcp-toolkit-main` (zip релізу) |
| venv | `C:\Tools\1c-mcp-toolkit\.venv` (fastapi, uvicorn, mcp, pydantic, spacy, pyahocorasick, toon-format==0.9.0b1) |
| Запуск / зупинка | `tools\mcp-toolkit\start-proxy.ps1` / `stop-proxy.ps1` (detached, лог `tools\mcp-toolkit\proxy.log`) |
| Порт | `6003` (env `PORT`), health `http://localhost:6003/health` |
| Канали | `conv21` → `D:\DB83\Conversion21` (КД 2.1.8.2), `conv30` → `D:\DB83\Conversion30` (КД 3.0.5.3) |

Запуск сесії 1С (без `/N` — у цих базах немає користувачів):

```powershell
& "C:\Program Files\1cv8\8.3.19.1150\bin\1cv8c.exe" `
  /F"D:\DB83\Conversion21" `
  /Execute"<проєкт>\.opencode\skills\1c-mcp-toolkit\bin\MCP_Toolkit.epf" `
  /C"startup;mode=proxy;url=http://localhost:6003;channel=conv21" `
  /DisableStartupDialogs
```

Обгортка REST для ручних запитів — `tools\mcp-toolkit\call.ps1`
(`-Channel`, `-Endpoint`, `-Query @{…}` для GET, `-Body @{…}` для POST, `-Raw`).
Вона сама декодує UTF-8 (інакше `Invoke-WebRequest` псує кирилицю) і пише тіло
UTF-8 без BOM.

**Перевірено на обох каналах:** `get_metadata` → `КонвертацияДанныхРедакция21`
2.1.8.2 / `КонвертацияДанных` 3.0.5.3, платформа 8.3.19.1150; `execute_query`
на conv21 → 3 рядки `Справочник.Конвертации` (`BASУправлениеТорговлей31` →
`БухгалтерияДляУкраины21` та ін.), на conv30 → 0 рядків (база порожня). Обгортки
`kd2_query.ps1` / `kd31_query.ps1` ходять тими самими каналами.

**Пастки:**

- вікно 1С мусить бути відкрите — команда чекає 180 с і завершується timeout,
  якщо сесію закрито (у логу проксі: `Command … timed out, cleaned up`);
- `$Endpoint?channel` у PowerShell розбирається як ім'я змінної `Endpoint?channel`,
  тому в URL треба `${Endpoint}` або конкатенація;
- у КД 2.1 (звичайні форми) обробка toolkit відкривається нормально: її власна
  форма керована, але режим сумісності бази (`8.2.13` / інтерфейс `8.2`) дозволяє
  керовані форми в звичайному застосуванні. Конфігурацію ніхто не змінює.

## 2. Реєстр баз — `.v8-project.json`

Файл у корені проєкту, описує базу для навичок `db-*`, `web-*`, `cfe-*`:

- `id`: `demobas`, аліаси: `demobas`, `демобас`, `база`, `bas`
- `type`: `file`, `path`: `D:\DB83\DemoBAS`
- `configSrc`: `D:\DB83\DemoBAS` (там же лежить XML-вигрузка конфігурації)
- `v8path`: `C:\Program Files\1cv8\8.3.19.1150\bin`
- `editingAllowedCheck`: `warn` — див. розділ 5
- `xsdPath`: `.v8-xsd`

Перевірка: `cf-info`, `meta-info`, `web-info` успішно читають цей реєстр і базу.

## 3. Що доустановлено на машині

| Компонент | Де | Для чого |
|-----------|----|----------|
| **v8unpack 1.2.13** (`pip`) | глобально (Python) | розбір/збірка `1Cv8.1CD`, `.cf/.cfe/.epf`, `Form.bin` |
| **Node.js 24.22.0 LTS** | `tools\node` (+ додано в User `PATH`) | навичка `web-test` |
| **PATH користувача** | `C:\Program Files\1cv8\8.3.19.1150\bin` (додано 2026-10-29) | `1cv8`, `1cv8c`, `ibcmd` без повного шляху; HKCU, прав адміністратора не потребувало |
| **Git for Windows 2.56.0.3** | `C:\Program Files\Git` (`Git\cmd` — у machine `PATH`, `Git\bin` — у user `PATH`) | контроль версій проєкту; `bash` 5.3.15 для `.sh`-скриптів навичок; Git LFS 3.8.1; GCM 2.9.1 для GitHub |
| **PowerShell 7.6.9** | MSIX `Microsoft.PowerShell`, `%LOCALAPPDATA%\Microsoft\WindowsApps\pwsh.exe` | UTF-8 типовий (BOM-обхід не потрібен), сучасний JSON, `&&`; запускати явно — `shell` OpenCode це 5.1 |
| **GitHub CLI 2.103.3** | `C:\Program Files\GitHub CLI\gh.exe` (у machine `PATH`) | авторизація на GitHub, створення репозиторію, PR; токен — у системному сховищі |
| **Playwright + Chromium 145** | `%LOCALAPPDATA%\ms-playwright`, `web-test/scripts/node_modules` | браузерна автоматизація веб-клієнта |
| **ffmpeg** | `%LOCALAPPDATA%\ms-playwright\ffmpeg-1011` | відеозапис сценаріїв (ставиться разом із Playwright) |
| **XSD-схеми формату 2.12** | `.v8-xsd\2.12` (22 файли) | валідація XML-вигрузки (`skd-validate`, `cf-validate`) |
| **docs репозиторію** | `.opencode/vendor/cc-1c-skills-port-opencode/docs` (41 файл) | довідники/специфікації з гілки `main` |
| **BSL Language Server 1.1.0-rc.7** (+ `1.0.7` як фолбек) | `tools\bsl-language-server\` | аналіз BSL: MCP-сервер `bsl-ls` і LSP (див. розділ 6). Java не потрібна — JRE всередині |
| **ExecutionPolicy = RemoteSigned** (CurrentUser) | реєстр Windows | щоб `powershell -File …` з SKILL.md запускались без `-ExecutionPolicy Bypass` |
| **OneScript 2.2.0** (портативний) | `C:\Tools\oscript-2.2.0` (`bin` — у user `PATH`) | виконання сценаріїв `.os`, `opm` 1.7.1, `vrunner` 3.0.2 (див. 3.3). Старий `C:\Tools\oscript` (1.9.4) лишився на диску, але з `PATH` прибраний і не використовується |
| **vanessa-runner 3.0.2** | `C:\Tools\oscript-2.2.0\lib\vanessa-runner` (ставиться `opm install vanessa-runner`) | запуск BDD-сценаріїв: `vrunner test vanessa`; обгортка — `tools\vanessa\run-vrunner.ps1` |
| **ADD 6.8.0** (пакет `add` із `opm`) | `C:\Tools\oscript-2.2.0\lib\add` | бібліотеки кроків для `vrunner`; його власний `bddRunner.epf` дає порожній прогін, тому раннер беруть із ADD 6.9.5 |
| **Vanessa-Automation 1.2.043.45** (single-EPF) | `C:\Tools\vanessa-automation\1.2.043.45\vanessa-automation-single.epf` | BDD-сценарії (Gherkin) проти живої бази; запуск — `tools\vanessa\run-vanessa.ps1` |
| **ADD 6.9.5** (пакет `vanessa-opensource/add`) | `C:\Tools\add\6.9.5\content` (`bddRunner.epf`, `xddTestRunner.epf`, `features\libraries`) | бібліотеки кроків для VA і раннер юніт-тестів `xddTestRunner` |

### 3.1. Git-репозиторій проєкту

Ініціалізовано 2026-10-30: гілка `main`, перший коміт `fa0ab83`, автор
`OlexaPud <pudoffan@gmail.com>` (глобальний `~/.gitconfig`).

**Віддалений репозиторій:** <https://github.com/OlexandrPudov/PowerPud> —
**приватний**, акаунт `OlexandrPudov`, `origin` = той самий URL (HTTPS).
Авторизація — токен `gh` CLI 2.103.3 у системному сховищі; для `git` — GCM
(`credential.helper=manager`), тож окремого PAT не потрібно.

У репозиторії 1573 файли (~16 MB): `AGENTS.md`, `1C-SETUP.md`, `docs/`,
`.opencode/` (власні навички + `vendor/`), `tools/` (скрипти), `.v8-xsd/`.

**Не версіонується** (`.gitignore`):

- `tmp/`, `work/`, `.cache/` — робочі артефакти, вигрузки обробок і індекс;
- `tools/node/`, `tools/bsl-language-server/`, `tools/query_console_vscode/` —
  скачувані бінарники (відновлюються скриптами);
- `node_modules/`, `__pycache__/`, `*.pyc`, `*.log`;
- `/skills/` — це junction на `.opencode/skills/`; ті самі файли вже в репозиторії,
  а Git не зберігає junction як посилання (інакше кожен файл задвоюється);
- `tools/demobas-conn.txt`, `*.env` — облікові дані (див. `AGENTS.md`).

`.gitattributes`: `* -text` — байтова точність, бо XML/BSL/MXL-вигрузки 1С чутливі
до кінців рядків; єдиний виняток — `*.sh text eol=lf` (bash-скрипти навичок).

**Ліцензійне застереження:** у репозиторії лежить
`.opencode/vendor/1c-ai-development-kit-master` під **AGPL-3.0** (див. розділ 1).
Локально це байдуже, але `git push` у публічний GitHub = розповсюдження AGPL-коду
зі зобов'язанням розкрити джерела або взяти комерційну ліцензію.

### 3.2. UI-набори: Playwright Test

Раннер збережених UI-наборів — `@playwright/test` 1.58.2 у корені проєкту
(`package.json`, `node_modules/` не версіонується). Браузер `chromium-1208` уже
стоїть у `%LOCALAPPDATA%\ms-playwright` і збігається з версією раннера, тому
`playwright install` не потрібен.

| Що | Де |
|----|----|
| Конфіг | `playwright.config.js` (ESM, `workers: 1`, таймаут 180 с) |
| Набори | `tests/ui/*.spec.js` |
| Димовий еталон | `tests/ui/smoke.spec.js` |
| Звіти | `playwright-report/`, `test-results/` (у `.gitignore`) |

```powershell
npm run test:ui                          # тільки офлайн-перевірки каркаса
$env:ONEC_URL='http://127.0.0.1:8081/demobas'
npm run test:ui                          # + живий сценарій веб-клієнта
npm run test:ui:headed                   # з видимим вікном браузера
npm run report                           # HTML-звіт останнього прогону
```

Адреса веб-клієнта — лише через `ONEC_URL`; якщо змінної немає, живий тест
позначається `skipped`, а каркасні перевірки все одно виконуються. Перевірено
2026-10-30: 2 passed, 1 skipped без змінної та 1 passed з `ONEC_URL`
(публікація `http://127.0.0.1:8081/demobas`, Apache 2.4).

### 3.3. Vanessa-Automation і vanessa-runner

BDD-сценарії можна гнати двома шляхами: автономно (VA single-EPF, без
OneScript) і через `vrunner test vanessa`. Обидва працюють; `vrunner` зручніший
для регулярних прогонів, бо сам знаходить фічі, складає jUnit і повертає код
виходу.

**Історія питання:** спершу хаб пакунків OneScript (`hub.oscript.io`) із цієї
мережі не резолвився, тому `opm install vanessa-runner` не проходив і
використовувався лише автономний запуск. Після підключення VPN хаб став
доступний, і `vanessa-runner` поставили. Дорогою з'ясувалося: `opm` 1.0.7 із
OneScript 1.9.4 не читає сучасний `packagedef`, тому OneScript замінено на
**2.2.0** (`opm` 1.7.1), а `vrunner` — на **3.0.2**.

| Що | Де |
|----|----|
| OneScript 2.2.0 + `opm` | `C:\Tools\oscript-2.2.0\bin` (у user `PATH`) |
| `vrunner` 3.0.2 | `C:\Tools\oscript-2.2.0\bin\vrunner.bat` |
| Бібліотеки кроків для `vrunner` (ADD 6.8.0) | `C:\Tools\oscript-2.2.0\lib\add` |
| `bddRunner.epf` для `vrunner` | `C:\Tools\add\6.9.5\content\bddRunner.epf` (ADD 6.9.5, з українськими підписами — див. 3.4) |
| Обгортка `vrunner` | `tools\vanessa\run-vrunner.ps1` |

```powershell
pwsh -NoProfile -File tools\vanessa\run-vrunner.ps1 -DryRun      # показати команду
pwsh -NoProfile -File tools\vanessa\run-vrunner.ps1 -Tags smoke  # прогін
```

Обгортка підставляє шляхи проєкту, `--bddrunner-path` (спершу ADD 6.9.5, далі
пакет із `opm`), пише `junit.xml` у `tmp\vanessa\vrunner-<мітка часу>\` і
повертає код 1, якщо є падіння. Перевірено 2026-10-30: `Tests 1, Failures 0`,
≈30 с. `bddRunner.epf` **із пакета `opm` (ADD 6.8.0) дає порожній прогін** —
401 с і жодного `junit.xml`, тому його як раннер не брати.

### 3.3.1. Vanessa-Automation автономно (без vrunner)

Автономний шлях лишається як запасний: VA — звичайний EPF, який запускається з
параметрами в `/C`, і йому не потрібні ні OneScript, ні `vrunner`.

| Що | Де |
|----|----|
| VA single-EPF | `C:\Tools\vanessa-automation\1.2.043.45\vanessa-automation-single.epf` |
| Бібліотеки кроків (ADD) | `C:\Tools\add\6.9.5\content\features\libraries` |
| Обгортка запуску | `tools\vanessa\run-vanessa.ps1` |
| Димова фіча | `tools\vanessa\features\smoke.feature` (тег `@smoke`) |
| Результати | `tmp\vanessa\<мітка часу>\` — `VAParams.json`, `scenarios.log`, `junit\junit.xml`, `allure\`, `status.log` |

```powershell
pwsh -NoProfile -File tools\vanessa\run-vanessa.ps1 `
  -Base 'D:\DB83\DemoBAS' -User 'Админенко (адміністратор)' -Tags smoke
```

Скрипт сам складає `VAParams.json` (каталог фіч, бібліотеки ADD, jUnit, Allure,
лог, статус), запускає платформу з `/C"StartFeaturePlayer;QuietInstallVanessaExt;VAParams=…"`
і повертає зведення: код виходу, тривалість, `Tests/Failures/Errors/Skipped`.
`-DryRun` показує командний рядок, нічого не запускаючи; `-Client 1cv8c.exe` —
тонкий клієнт замість товстого; `-ParamsFile` — свій готовий `VAParams.json`.

Коди `status.log`: `0` — усі сценарії пройшли, `1` — були падіння. Перевірено
2026-10-30 на `D:\DB83\DemoBAS`: димова фіча — `Tests 1, Failures 0`, прогін ≈42 с
(≈25 с із них — завантаження бібліотек кроків).

Кроки Gherkin звіряти з наявними: невідомий крок дає `Pending: Не найдена
процедура или функция для выполнения шага …` і позначається як падіння. Робочі
приклади без керування вікнами — `В метаданных есть справочник "…"`,
`В метаданных есть реквизит "…"`.

### 3.4. Українські підписи в `bddRunner.epf`

У `bddRunner` від Vanessa-ADD підписи були російською та ще ~18 мовами, а
української не було зовсім: на 806 блоків `ru` — **0 блоків `uk`**. Правки
вносяться не в бінарник, а в джерела, які потім збираються назад:

1. розбір обробки — навичка `epf-dump` (`work\bddrunner\src`);
2. словник перекладу `tools\vanessa\bddrunner-uk.json` — 598 пар `ru → uk`;
3. `tools\vanessa\patch-bddrunner-uk.py` — у кожен блок `<v8:item>` з `ru`
   додає парний `uk`, у виклики `НСтр("ru = '…'")` додає `uk = '…'`, а блоки,
   де російський текст помилково позначений як `en` (таких у ADD два), отримують
   і `ru`, і `uk`; заміна текстова, щоб не зачепити решту файлу;
4. збірка — навичка `epf-build` (перевірка модулів і обробників проходить);
5. встановлення на місце з резервною копією `bddRunner.epf.orig`.

Усе однією командою:

```powershell
pwsh -NoProfile -File tools\vanessa\build-bddrunner-uk.ps1 -Verify
```

| Що | Де |
|----|----|
| Оригінал (недоторканий) | `C:\Tools\add\6.9.5\content\bddRunner.epf.orig` |
| Пропатчений | `C:\Tools\add\6.9.5\content\bddRunner.epf` |
| Копія артефакту | `tools\vanessa\bin\bddRunner-uk.epf` (не версіонується) |
| Словник | `tools\vanessa\bddrunner-uk.json` (версіонується) |

Перевірено 2026-10-30: контрольний розбір зібраного файлу дає `ru = 809,
uk = 809` (повний паритет), `check-localization.ps1` — 0 помилок, а `vrunner`
з цим раннером проходить димову фічу — `Tests 1, Failures 0`.

Українські підписи показуються, коли мова інтерфейсу сеансу — українська;
платформа сама вибирає потрібний `<v8:item>` за кодом мови, російські
лишаються для російських сеансів. Конфігурація бази при цьому не змінюється —
патчиться лише файл раннера в `C:\Tools`.

### 3.5. liteExchange — фреймворк інтеграції (зовнішній ресурс)

Репозиторій: <https://github.com/OlexandrPudov/liteExchange> (форк
`liteappsru/liteExchange`, GPL-3.0, останній коміт 2020, 289 КБ). Доставляється
як розширення (AddOn) з префіксом `ле`, мінімальна платформа 8.3.9, режим
сумісності 8.3.12 — збігається з нашою базою.

**Що дає:** HTTP-сервіс `ex` (GET/POST/PUT/DELETE/PATCH/OPTIONS) → рушій
`леLiteExchange2` (витягується з загального макета у файл і підключається як
зовнішня обробка). Компоненти: HTTP-конектор (`леКоннекторHTTP`), JSON-серіалізатор
(`леРаботаСJSON`), конвертер об'єктів 1С (`ле1сКонвертер`), аналізатор даних,
GZip, багатопоточність, черги повідомлень. Концепція — «практично миттєвий обмін»
через HTTP-сервіси замість КД2/КД3/XML.

**Стан у DemoBAS (2026-10-30):** клоновано в `work\liteExchange` (поза git,
gitignored). Зібрано CFE `work\le-build\liteExchange2.cfe` (94 КБ) і
завантажено в базу як розширення `liteExchange2`. Перевірка `/db-cfe-admin`:
применимость ОК, модули ОК (ThinClient, Server). Для роботи рушія (витяг
зовнішньої обробки) **безпечний режим має бути вимкнений** — зробити вручну:
Конфігуратор → Расширения конфигурации → `liteExchange2` → властивості →
«Безопасный режим» = Нет. Після завантаження розширення мова за замовчуванням
адаптована з `Русский` на `Украинский` (контрольована властивість), додано
мову `Украинский` — це локальна правка в клоні, оригінал у GitHub не чіпався.

**Ліцензія GPL-3.0:** якщо інтегрувати в продукт, що поширюється, — обов'язки
GPL. Локально байдуже, але публічний репозиторій з кодом liteExchange = GPL.

Повне порівняння з локальним стеком (архітектура, матриця можливостей, ризики,
що варте запозичення) — `docs\liteExchange-vs-local.md`.

**Оцінка:** закриває нішу швидкого HTTP-обміну й вебхуків, але проєкт
заморожений (2020), документація — wiki, код російською, залежить від витягу
зовнішньої обробки з макета (ризик безпечного режиму). Для наших задач
(MCP-toolkit, codex-test-bridge, КД 2.0/3.1) — не заміна, а додатковий
інструмент, якщо знадобиться онлайн-обмін з зовнішніми сервісами
(AMO CRM, Бітрікс24, інтернет-магазини). Для звичайної синхронізації баз
1С залишаємо КД 3.1.

### 3.6. MCP-сервери (4 підключені) і локалізований `MCP_Toolkit.epf`

Конфіг — `.opencode/opencode.json` → `mcp.servers`:

| Сервер | Тип | Інструментів | Вимога |
|---|---|---|---|
| `bsl-ls` | local | 13 | BSL Language Server у `tools\bsl-language-server` |
| `1c-bridge` | local | 10 | Apache + розширення `CodexTestBridge` (`hs/codex-test`) |
| `1c-mcp-toolkit` | remote `http://127.0.0.1:6003/mcp` | 12 | проксі `tools\mcp-toolkit\start-proxy.ps1` + сесія 1С із `channel=default` |
| `vrunner` | local `tools\mcp\vrunner-mcp.cmd` | 61 | OneScript 2.2.0; обгортка додає `oscript` у `PATH` |

Вендорний набір `1c-code-metadata-mcp`, `1c-graph-metadata-mcp`, `1C-docs-mcp`,
`1c-ssl-mcp`, `1c-templates-mcp`, `1c-code-check-mcp`, `1c-qa` **не встановлено** —
це окремі сервіси, яких немає ні на диску, ні в навичках; 15 навичок `ai_rules_1c`
через це лишаються текстом (`docs\skills-health.md`).

**Локалізація `MCP_Toolkit.epf`** (правило `1c-localization`): 119 блоків
`<Title>/<Synonym>/<ToolTip>` двома мовами, 46 повідомлень через `НСтр`.
Робоча обробка — `.opencode\skills\1c-mcp-toolkit\bin\MCP_Toolkit.epf` (оригінал
поруч `MCP_Toolkit.epf.orig`), джерела — `tools\mcp-toolkit-uk\src` (формат 2.12).
Апстрімні джерела — 2.20, платформа 8.3.19 їх не читає, тому схема «вигрузити
2.12 → локалізувати → зібрати». Скрипт і перевірки — `tools\mcp-toolkit-uk\README.md`.
Перевірено в живому клієнті (`1c-client-test`, 8 дій, `passed`) і викликом
`execute_query` через MCP — 4 рядки зі `Справочник.Валюты`.

## 4. Локальні лагодження (перезаписуються при оновленні!)

Деталі — `.opencode/vendor/cc-1c-skills-port-opencode/LOCAL-PATCHES.md`.
Коротко: 4 скрипти `web-info/web-publish/web-stop/web-unpublish` визначають корінь
проєкту як `$PSScriptRoot\..\..\..\..`, що при вендорній установці вказує на теку
вендора. Виправлено на пошук найближчого каталогу з `.v8-project.json` вгору від CWD.

Окремо: навички з `Desko77` (розділ 1.1) **не патчаться** — замість правки шляхів
у корені проєкту є junction `skills` → `.opencode\skills`.

Правки в навичках пакета C (BOM у `1c-mcp-toolkit/scripts`, `[AllowEmptyString()]`
у `start-1c.ps1`, `-Channel` у обгортках КД, docstring `mslx_inspect.py`) —
у розділі 1.2, список «Локальні зміни в цих копіях».

## 5. Стан конфігурації: підтримка вендора

`D:\DB83\DemoBAS\Ext\ParentConfigurations.bin` присутній → конфігурація на підтримці
постачальника і **read-only** («можливість изменения выключена»). Наслідки:

- `meta-info` показує: «правки невозможны без включения».
- Пряма правка об'єктів вендора заблокована (м'яко, бо `editingAllowedCheck = warn`).

**Правильний шлях для доробок — розширення (CFE):** навички `cfe-init`, `cfe-borrow`,
`cfe-patch-method`, `db-cfe-admin` (безпечно, не ламає оновлення вендора).

Якщо потрібна правка самої типової конфігурації:
```powershell
# 1) увімкнути можливість зміни всієї конфігурації
powershell -NoProfile -File ".opencode/vendor/cc-1c-skills-port-opencode/.opencode/skills/support-edit/scripts/support-edit.ps1" -Path "D:\DB83\DemoBAS" -Capability on
# 2) точково зняти замок з потрібного об'єкта
... -Path "Documents\АвансовыйОтчет.xml" -Set editable
```
Це усвідомлена дія: або об'єкт далі тягне оновлення вендора (`editable`, можливі
конфлікти злиття), або виводиться з-під оновлень (`off-support`).

## 6. MCP-сервери для 1С

### 6.1. Робочий сервер: BSL Language Server (`bsl-ls`)

Підключений і перевірений на цій машині. Це
[1c-syntax/bsl-language-server](https://github.com/1c-syntax/bsl-language-server) (LGPL-3.0),
у якого з гілки 1.1 є **вбудований MCP-режим** — той самий рушій, що аналізує BSL в
редакторі, стає доступним агенту. **Java не потрібна**: дистрибутив
`bsl-language-server_win.zip` — це jpackage app-image із вбудованою JRE.

- Встановлено: `tools\bsl-language-server\1.1.0-rc.7\` (робоча) та `1.0.7\` (стабільний фолбек)
- Конфіг: `.opencode\opencode.json` → `mcp.servers.bsl-ls` + `lsp.bsl-language-server`
- Транспорт: stdio (`bsl-language-server.exe mcp`), протокол `legacy` (rev. 2025-11-25)

**13 інструментів:** `analyze_file`, `document_symbols`, `find_references`, `call_hierarchy`,
`definition`, `hover`, `type_at_position`, `type_info`, `global_member_info`,
`global_member_search`, `list_/register_/unregister_workspace_folder`.

#### Потрібна реєстрація воркспейсу (головна особливість)

Інструменти відповідають лише про файли **всередині зареєстрованої теки**. OpenCode
оголошує коренем теку сесії (`C:\Users\User\Documents\Типовий проєкт`), а вигрузка лежить
поза нею, тож її треба зареєструвати явно:

```
register_workspace_folder(path = "D:\DB83\DemoBAS")
```

Це **індексує всю конфігурацію — ~5 хвилин** (заміряно через OpenCode: 314 с). Індекс на
диск не пишеться (`%USERPROFILE%\.bsl-language-server\cache` лишається порожнім), тому
реєстрація повторюється при кожному старті сервера, тобто раз за запуск OpenCode.
Порядок дій записано в `AGENTS.md`, тому агент виконує його сам.

Через довгу індексацію в `mcp.servers.bsl-ls.timeout` виставлено `execution: 900000`:
дефолтні 5 с обірвали б реєстрацію.

#### Чому `1.1.0-rc.7`, а не реліз

`register_workspace_folder` є лише в гілці `develop` / пререлізах `1.1.0-rc.*`. У
стабільному `1.0.7` воркспейс задається **тільки** через MCP roots, а OpenCode оголошує
єдиним коренем теку сесії — отже файли з `D:\DB83\DemoBAS` були б недосяжні. `1.0.7`
лишено в `tools\bsl-language-server\1.0.7\` на випадок нестабільності RC; перемикання —
один рядок `command` у `opencode.json`.

Альтернатива без RC: відкривати OpenCode з коренем `D:\DB83\DemoBAS` (або покласти туди
junction із кореня цього проєкту). Тоді roots спрацює сам, але OpenCode почне обходити
1,5 ГБ вигрузки власними засобами пошуку, і разом із теку доведеться переносити
`.opencode` та `.v8-project.json`.

#### Що це замінює з платного набору

| Платний сервер | Покриття BSL LS |
|---|---|
| `1c-syntax-checker-mcp` | ✅ повністю (`analyze_file`) |
| `1C-docs-mcp` | частково — `type_info`, `global_member_info`, `global_member_search` |
| `1c-code-metadata-mcp` | частково — `document_symbols` по модулю |
| `1c-graph-metadata-mcp` | частково — `find_references`, `call_hierarchy` (у межах індексу) |

Не покриває: пошук і граф **метаданих**, пошук по **БСП/SSL**, тексти синтакс-помічника,
виконання на живій ІБ.

### 6.2. LSP для `.bsl`

Той самий бінарник підключено як LSP (`lsp.bsl-language-server`, розширення `.bsl`, `.os`).
Але діагностики й переходи працюють лише для файлів у корені воркспейсу, а вигрузка поза
ним, тож **зараз LSP практично не активний** — і це нормально, усе потрібне дає MCP.
Корисним LSP стане, якщо відкрити OpenCode з коренем `D:\DB83\DemoBAS`.

### 6.3. Платні сервери (не підключені)

Сервери, на які посилаються навички (`1c-code-metadata-mcp`, `1c-graph-metadata-mcp`,
`1c-syntax-checker-mcp`, `1C-docs-mcp`, `1c-ssl-mcp`, `1c-templates-mcp`,
`1c-code-check-mcp`, `1c-data-mcp`), **не є вільними пакетами з цих репозиторіїв**.
Це комерційні Docker-образи екосистеми [vibecoding1c.ru](https://vibecoding1c.ru)
(автор `comol`), документація — `comol/OneRPADocs` → книга `mcp-servery-1c`.

Заглушки прибрано з `opencode.json`, щоб не засмічувати каталог інструментів; вимоги
лишено тут. Перевірено на цій машині:

| Умова | Стан |
|---|---|
| `vibecoding1c.ru` (ліцензії, образи) | **недоступний** — DNS → 176.57.64.51, порти 80/443 не відповідають |
| Docker | не встановлено |
| WSL2 | `wsl.exe` є, дистрибутив не налаштований |
| 1C:EDT | не встановлено |
| `LICENSE_KEY` | потрібен, без нього образи не стартують |

Для активації також потрібні: провайдер ембеддінгів (API-ключ) для векторної індексації,
Docker (+ Neo4j для графа) і `CODE_PATH` — у нас `D:\DB83\DemoBAS`.

Імена серверів = префікс інструментів (`<server>_<tool>`), тому змінювати їх варто лише
свідомо — навички `1c-*` шукають сервери за цими назвами.

Формальної залежності немає: **увесь набір `cc-1c-skills` (81 навичка) працює без MCP** —
через PowerShell + CLI платформи. MCP лише додає семантичний пошук, граф впливу й живе
виконання на ІБ.

### 6.4. Інше без ліцензії

- **Apache** — ставиться автоматично під час першого `/web-publish` у `tools\apache24`
  (шлях уже виправлено патчем).
- **Playwright MCP** (`npx @playwright/mcp`) — вільний, але `web-test` має власний
  інстальований Playwright-раннер, тож окремої потреби немає.

## 7. Оновлення джерел

Git не встановлено, тому — ZIP-ом:

```powershell
$u = "https://codeload.github.com/Nikolay-Shirokov/cc-1c-skills/zip/refs/heads/port-opencode"
Invoke-WebRequest $u -OutFile "$env:TEMP\cc.zip"
Expand-Archive "$env:TEMP\cc.zip" "$env:TEMP\cc" -Force
# скопіювати .opencode\skills поверх, потім ПОВТОРИТИ патч із LOCAL-PATCHES.md
```
Аналогічно інші два репозиторії (гілки `master` / `main`).

### Оновлення BSL Language Server

```powershell
# стабільний реліз
$u = "https://github.com/1c-syntax/bsl-language-server/releases/latest/download/bsl-language-server_win.zip"
# або конкретний пререліз (потрібен для register_workspace_folder)
$u = "https://github.com/1c-syntax/bsl-language-server/releases/download/v1.1.0-rc.7/bsl-language-server_win.zip"

Invoke-WebRequest $u -OutFile "$env:TEMP\bsl.zip" -UseBasicParsing
Add-Type -AssemblyName System.IO.Compression.FileSystem
[System.IO.Compression.ZipFile]::ExtractToDirectory("$env:TEMP\bsl.zip", "tools\bsl-language-server\<версія>")
# усередині архіву тека bsl-language-server\ — підняти її вміст на рівень вище
# потім оновити шлях у .opencode\opencode.json (lsp і mcp.servers.bsl-ls)
```

## 8. Відкат

```powershell
# політика запуску
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy Restricted -Force
# PATH (прибрати tools\node)
$p = [Environment]::GetEnvironmentVariable('Path','User')
[Environment]::SetEnvironmentVariable('Path', (($p -split ';' | Where-Object { $_ -notlike '*Типовий проєкт\tools\node*' }) -join ';'), 'User')
# BSL LS: прибрати з .opencode\opencode.json блок "mcp.servers.bsl-ls" і "lsp", видалити tools\bsl-language-server
# (нічого поза проєктом не інсталюється; єдине, що лишається — кеш %USERPROFILE%\.bsl-language-server)
```
