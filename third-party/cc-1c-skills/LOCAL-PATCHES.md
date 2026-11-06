# LOCAL-PATCHES — локальні правки вендорних навичок

Ці правки **не є частиною** апстрім-репозиторію `Nikolay-Shirokov/cc-1c-skills`
і будуть **втрачені** при перевстановленні/оновленні ZIP-ом. Після оновлення —
застосувати повторно.

## Оновлення до свіжого `port-opencode` (2026-10-29)

Набір оновлено від початкового снепшоту до **коміту `0a791a97d28847e0dd020778c603f07a71beee1a`**
(гілка `port-opencode`, 81 навичка): оновлено **180 файлів** у 45 навичках
(+4 нові файли в `web-test`: `dom/html-field.mjs`, `engine/forms/file-dialog.mjs`,
`engine/forms/html-field.mjs`, `engine/os/win-file-dialog.ps1`), додано маркер
`.cc-1c-skills.json` із хешем коміту.

**Як оновлювалося** (повторювано, ідемпотентно):

```powershell
Invoke-WebRequest "https://codeload.github.com/Nikolay-Shirokov/cc-1c-skills/zip/refs/heads/port-opencode" -OutFile tmp\po.zip
Expand-Archive tmp\po.zip tmp -Force
powershell -NoProfile -File tools\update-cc-1c-skills.ps1 -Sources tmp\cc-1c-skills-port-opencode\.opencode\skills -DryRun
powershell -NoProfile -File tools\update-cc-1c-skills.ps1 -Sources tmp\cc-1c-skills-port-opencode\.opencode\skills
```

Скрипт копіює лише відмінні файли, а потім **сам повторно застосовує патч 1** до
чотирьох `web-*` скриптів (див. нижче). Наші додані навички (`1c-client-test`,
`db-query`) і junction-и скрипт не чіпає — їх в апстрімі немає.

**Що дало оновлення (по суті, не косметика):**

| Навичка / група | Зміна |
|---|---|
| усі 45 навичок зі скриптами | `(Get-Location).Path` → `.ProviderPath`; у `db-*` та `epf-build` відносний шлях до бази рахується від кореня проєкту (каталог `.v8-project.json`), а не від тимчасового каталогу |
| `epf-build`, `stub-db-create` | захист від шляху вигляду `C:x` (раніше мовчки трактувався від поточного каталогу диска); запуск платформи через потік із закритим stdin — не висить на успадкованих пайпах (`crashpad_handler` у 8.5) |
| `cf-edit` і споріднені | `ConvertFrom-Json -NoEnumerate` та `-DateKind String` — обхід розгортання одноелементного масиву й псування дат у pwsh 7.5+ (issue #136); під 5.1 ключі просто не передаються |
| `web-test` | 16 файлів коду: діалог вибору файлу, HTML-поле, правки навігації/очікувань/запису |
| 25 навичок | лише рядок версії в шапці (`v1.x → v1.y`) — змістовних правок немає |

**Резервна копія до оновлення:** `tmp\vendor-cc-1c-skills-backup-20261029-1815.zip`
(6,33 МБ) — відновлення: розпакувати поверх
`.opencode\vendor\cc-1c-skills-port-opencode\.opencode\skills`.

**Перевірено після оновлення:** 76 `.ps1` розбираються (`Parser::ParseFile`, 0 помилок),
75 `.py` компілюються (`py_compile`, 0 помилок), `cf-info` (DemoBAS: формат 2.12,
підтримка вендора, сумісність 8.3.12), `meta-info` (`Справочник.Валюты`, 8
реквізитів), `web-info` (корінь проєкту, а не каталог вендора), `db-query` (32-бітний
рантайм: `Количество(*)` по `Справочник.Валюты` = 4).

**Розбіжність з апстрімом зараз — рівно 4 файли:** `web-info`, `web-publish`,
`web-stop`, `web-unpublish` (патч 1). Перевірка: `tools\update-cc-1c-skills.ps1 -DryRun`
показує лише їх.

## Патч 1 — визначення кореня проєкту в `web-*` скриптах

**Причина.** Навички стоять у `.opencode/vendor/cc-1c-skills-port-opencode/.opencode/skills/`.
Скрипти `web-info`, `web-publish`, `web-stop`, `web-unpublish` обчислювали корінь як
`(Get-Item $PSScriptRoot).Parent.Parent.Parent.Parent.FullName`, що для такого
розташування дає теку вендора, а не корінь проєкту. Наслідок: Apache шукався в
`.opencode/vendor/cc-1c-skills-port-opencode/tools/apache24`.

Решта ~35 скриптів корінь не обчислюють, а шукають `.v8-project.json` вгору від CWD —
це коректно.

**Файли та місце.** Блок `if (-not $ApachePath) { ... }`:
- `web-info/scripts/web-info.ps1`
- `web-stop/scripts/web-stop.ps1`
- `web-unpublish/scripts/web-unpublish.ps1`
- `web-publish/scripts/web-publish.ps1`

**Було:**
```powershell
if (-not $ApachePath) {
    $projectRoot = (Get-Item $PSScriptRoot).Parent.Parent.Parent.Parent.FullName
    $ApachePath = Join-Path $projectRoot "tools\apache24"
}
```

**Стало:**
```powershell
if (-not $ApachePath) {
    # Project root: nearest ancestor holding .v8-project.json (fallback: vendored layout)
    $projectRoot = $null
    $d = (Get-Location).Path
    for ($i = 0; $i -lt 20 -and $d; $i++) {
        if (Test-Path (Join-Path $d ".v8-project.json")) { $projectRoot = $d; break }
        $p = [System.IO.Path]::GetDirectoryName($d)
        if ($p -eq $d) { break }
        $d = $p
    }
    if (-not $projectRoot) { $projectRoot = (Get-Item $PSScriptRoot).Parent.Parent.Parent.Parent.FullName }
    $ApachePath = Join-Path $projectRoot "tools\apache24"
}
```

**Перевірка:**
```powershell
powershell -NoProfile -File ".opencode/vendor/cc-1c-skills-port-opencode/.opencode/skills/web-info/scripts/web-info.ps1"
# очікується Path: C:\Users\User\Documents\Типовий проєкт\tools\apache24
```

## Патч 2 — навичка `1c-client-test` перенесена з гілки `main`

**Причина.** У `port-opencode` цієї навички немає (там 81 навичка, серед них
`role-edit`, `v8-xsd-fetch`, але без `1c-client-test`); у `main` вона є. Це єдина
навичка набору для runtime-перевірки товстого/тонкого клієнта — тобто для бази без
нашого розширення `CodexTestBridge`.

**Що зроблено.** Каталог скопійовано в `.opencode/skills/1c-client-test`, у
`SKILL.md` і `references/scenario.md` замінено `${CLAUDE_SKILL_DIR}` на
`.opencode/skills/1c-client-test` (конвенція шляхів `port-opencode`).

**Перевірка:**
```powershell
# 1) офлайн, без запуску 1С
powershell -NoProfile -File ".opencode/skills/1c-client-test/scripts/client-test.ps1" `
  -ScenarioPath "tmp\client-scenario.json" -ValidateScenarioOnly
# → [OK] Scenario is valid (N actions)

# 2) на живій базі — обов'язково з явним -V8Path: у tools\v8shim немає 1cv8c.exe
powershell -NoProfile -File ".opencode/skills/1c-client-test/scripts/client-test.ps1" `
  -V8Path "C:\Program Files\1cv8\8.3.19.1150\bin" -InfoBasePath "D:\DB83\DemoBAS" `
  -UserName "<повне ім'я користувача>" -Client Thin `
  -ScenarioPath "tmp\client-scenario.json" -OutputDir "tmp\client-test"
# → [OK] Runtime test passed; result.json: Status=passed
```

## Патч 3 — навичка `db-query` перенесена з гілки `main` (+ 32-бітний рантайм)

**Причина.** У `port-opencode` навички `db-query` немає (read-only запити через
COMConnector); є вона в `main`. Локально потрібна, коли треба незалежно від нашого
розширення `CodexTestBridge` перевірити дані запитом.

**Що зроблено.**
1. Каталог скопійовано в `.opencode/skills/db-query`, у `SKILL.md` замінено
   `${CLAUDE_SKILL_DIR}` на `.opencode/skills/db-query`.
2. **Платформа тут 32-бітна** (`1cv8.exe` і `comcntr.dll` — x86, хоча шлях без
   `(x86)`), тому `V83.COMConnector` зареєстрований 32-бітним
   `C:\Windows\SysWOW64\regsvr32.exe`. У прикладах команд `SKILL.md` інтерпретатор
   замінено на `C:\Windows\SysWOW64\WindowsPowerShell\v1.0\powershell.exe`,
   додано блок «32-битный рантайм — обязательно».
3. Python-варіант (`scripts/db-query.py`) тут непридатний: `python` — x64 і не
   може підняти 32-бітний in-proc COM-сервер. Користуватися лише `.ps1`.

**Перевірка:**
```powershell
C:\Windows\SysWOW64\WindowsPowerShell\v1.0\powershell.exe -NoProfile `
  -ExecutionPolicy Bypass -File ".opencode\skills\db-query\scripts\db-query.ps1" `
  -InfoBasePath "D:\DB83\DemoBAS" -UserName "<повне ім'я>" `
  -QueryText "ВЫБРАТЬ КОЛИЧЕСТВО(*) КАК Всего ИЗ Справочник.Валюты"
# → {"ok": true, "rowCount": 1, "rows": [{"Всего": 4}]}
```

Реєстрація COMConnector виконана користувачем вручну (потрібні права
адміністратора) — `SysWOW64\regsvr32.exe comcntr.dll`.

## Патч 4 — junction-и `.opencode\skills\<id>` на вендорні навички

**Причина.** Кожен `SKILL.md` набору викликає скрипти шляхом
`".opencode/skills/<id>/scripts/…"`, а файли лежать у
`.opencode/vendor/cc-1c-skills-port-opencode/.opencode/skills/…`. Без junction-ів
ці шляхи не існують (перевірено: `skills\epf-build` був відсутній), тобто
документовані команди не працювали.

**Що зроблено.** Для всіх навичок набору створено junction
`.opencode\skills\<id>` → відповідний каталог у `vendor`. Створення прав
адміністратора не потребує. Оновлення вендора підхоплюється без правки SKILL.md.

**Перевірка:**
```powershell
Test-Path skills\epf-build\scripts\epf-build.ps1   # True
Test-Path skills\1c-client-test\scripts\client-test.ps1   # True
```

## Патч 5 — `epf-build`: стуб-база под формат 2.12 (платформа 8.3.19)

**Причина.** `epf-build` перед упаковкой собирает временную базу-стуб и проверяет
модули штатным `/CheckConfig`. Стуб получает режим совместимости по версии формата
исходников, но в таблице `$compatByFormat` не было формата **2.12** (наш формат
вигрузки), поэтому подставлялся `Version8_3_24` — и на 8.3.19 сборка падала
«необходима версия платформы не меньше 8.3.24» либо не проверяла модули вовсе.

**Файл.** `epf-build/scripts/stub-db-create.ps1`, строка с `$compatByFormat`:

```
"2.12" = "Version8_3_12";   # добавлено (было: только 2.13–2.16)
```

**Что это даёт.** Полноценный компиляционный гейт для EPF/ERF на нашей платформе:

```powershell
powershell -NoProfile -File ".opencode\skills\epf-build\scripts\epf-build.ps1" `
  -InfoBasePath "<файлова база>" -SourceFile "<...>\MCPToolkit.xml" `
  -OutputFile "tmp\check.epf" -Checks modules
```

`/LoadExternalDataProcessorOrReportFromFiles` модулі **не** компілює — без цієї
перевірки синтаксична помилка доїжджає до користувача і падає при відкритті форми
(саме так сталося з локалізацією MCPToolkit: зайва/нестача дужки в `НСтр`).

**Перевірка гейта (негативний тест).** Навмисно зіпсований рядок у
`ФормаНастройкиТочнойАнонимизации` дає рівно ту саму помилку, що бачив користувач,
і код виходу 1:

```
{Обработка.MCPToolkit.Форма.ФормаНастройкиТочнойАнонимизации.Форма(1271,130)}: Очікується символ ')'
```

Після виправлення той самий виклик повертає 0.
